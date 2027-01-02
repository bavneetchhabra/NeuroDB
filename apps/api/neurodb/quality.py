"""DataDNA. Classify visible evidence before applying a report's city filter."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from .matching import exchange_groups

WINDOW = timedelta(minutes=30)


@dataclass(frozen=True)
class Order:
    id: str
    merchant: str
    city: str
    amount: int
    time: datetime


@dataclass(frozen=True)
class Payment:
    id: str
    merchant: str
    ref: str
    amount: int
    time: datetime
    observed: str | None
    assigned: str | None = None

    @property
    def target(self):
        return self.observed if self.assigned is None else self.assigned


def failures(p, order):
    if order is None:
        return ["unknown_order"]
    reasons = []
    if p.merchant != order.merchant:
        reasons.append("merchant_mismatch")
    if p.amount != order.amount:
        reasons.append("amount_mismatch")
    if not timedelta() <= p.time - order.time <= WINDOW:
        reasons.append("outside_window")
    return reasons


def exchanges(orders, payments, fixed, pool, scope, check):
    """Find what relinking existing payments could change, without changing any link.

    Peers share a merchant and amount. If all of them are in the report, trading
    orders permutes equal amounts and every city total stays the same. A total can
    move only when a group crosses the report boundary and spans several cities.
    """
    # A reviewed link is settled evidence and cannot trade places.
    holder = {oid: pid for pid, oid in fixed.items() if payments[pid].assigned is None}
    edges = {
        pid: [holder[o] for o in pool[pid] if holder.get(o, pid) != pid]
        for pid in holder.values()
    }
    unsettled, moving, cities = set(), set(), {}
    for group in exchange_groups(edges, check):
        members = set(group)
        names = {orders[fixed[pid]].city for pid in group}
        if len(names) > 1 and members & scope and members - scope:
            unsettled |= names
            moving |= members
        for pid in members & scope:
            check()
            # An edge inside the group lies on a cycle, so each option is possible.
            cities[pid] = sorted(
                {orders[o].city for o in pool[pid] if holder.get(o) in members}
            )
    return sorted(unsettled), moving, cities


@dataclass(frozen=True)
class Neighborhood:
    scope: set  # Payments inside the report.
    payments: set  # Those, plus every payment they compete or share evidence with.
    orders: set
    references: set
    pool: dict  # Orders each payment could match by merchant, amount and time.
    by_reference: dict


def neighborhood(orders, payments, start, end, check, merchant=None):
    """Follow competition across time boundaries, ignoring disconnected external cases."""
    index, references, users = defaultdict(list), defaultdict(list), defaultdict(list)
    for o in orders.values():
        check()
        index[o.merchant, o.amount].append((o.time, o.id))
    for group in index.values():
        group.sort()
    pool = {}
    for p in payments.values():
        check()
        references[p.merchant, p.ref].append(p.id)
        group = index[p.merchant, p.amount]
        first = bisect_left(group, p.time - WINDOW, key=lambda pair: pair[0])
        last = bisect_right(group, p.time, key=lambda pair: pair[0])
        pool[p.id] = [oid for _, oid in group[first:last]]
        if p.target is not None:
            users[p.target].append(p.id)
        for oid in pool[p.id]:
            check()
            users[oid].append(p.id)

    scope = {
        p.id
        for p in payments.values()
        if start <= p.time < end and (merchant is None or p.merchant == merchant)
    }
    pending = list(scope)
    relevant, seen_orders, seen_refs = set(), set(), set()
    while pending:
        check()
        pid = pending.pop()
        if pid in relevant:
            continue
        relevant.add(pid)
        p = payments[pid]
        ref = p.merchant, p.ref
        if ref not in seen_refs:
            pending.extend(references[ref])
            seen_refs.add(ref)
        for oid in [p.target, *pool[pid]]:
            if oid is not None and oid not in seen_orders:
                pending.extend(users[oid])
                seen_orders.add(oid)
    return Neighborhood(scope, relevant, seen_orders, seen_refs, pool, references)


def inspect_case(orders, payments, start, end, check, merchant=None):
    near = neighborhood(orders, payments, start, end, check, merchant)
    scope, relevant, pool = near.scope, near.payments, near.pool
    seen_refs, references = near.references, near.by_reference
    findings, conflicts, copies = [], set(), {}
    fixed, reserved, choices = {}, defaultdict(list), {}

    def flag(pid, kind, **details):
        p = payments[pid]
        evidence = dict(
            merchant=p.merchant,
            provider_ref=p.ref,
            amount_paise=p.amount,
            captured_at=p.time.isoformat(),
            observed_order_id=p.observed,
            effective_order_id=p.target,
            in_report=pid in scope,
            **details,
        )
        findings.append(
            dict(payment_id=pid, kind=kind, evidence=evidence, candidates=[])
        )
        # A swap matters only to some totals. ProofDB decides per report.
        if kind not in ("missing_link", "exact_retry", "possible_swap"):
            conflicts.add(kind)

    for ref in sorted(seen_refs):
        check()
        ids = sorted(references[ref])
        originals = {
            (payments[i].time, payments[i].amount, payments[i].observed) for i in ids
        }
        targets = {payments[i].target for i in ids if payments[i].target is not None}
        if (
            len(originals) > 1
            or len(targets) > 1
            or any(payments[i].assigned for i in ids[1:])
        ):
            for pid in ids:
                flag(pid, "reference_conflict", related=ids)
        else:
            for pid in ids[1:]:
                copies[pid] = ids[0]
                flag(pid, "exact_retry", retained_id=ids[0])

    kept = sorted(relevant - copies.keys())
    for pid in kept:
        check()
        p = payments[pid]
        if p.target is None:
            continue
        reserved[p.target].append(pid)
        order = orders.get(p.target)
        issues = failures(p, order)
        for issue in issues:
            details = (
                {}
                if order is None
                else dict(
                    order_amount_paise=order.amount,
                    order_merchant=order.merchant,
                    ordered_at=order.time.isoformat(),
                    city=order.city,
                )
            )
            flag(pid, issue, **details)
        if not issues:
            fixed[pid] = p.target
    for oid, ids in reserved.items():
        if len(ids) > 1:
            for pid in ids:
                flag(pid, "duplicate_assignment", related=ids)

    unsettled, moving, swap_cities = exchanges(
        orders, payments, fixed, pool, scope, check
    )
    eligible = {}
    for pid in kept:
        check()
        p = payments[pid]
        if p.target is not None:
            # A plausible swap is indistinguishable from a legitimate pair.
            # Surface the uncertainty without replacing either observed link.
            if pid in fixed and p.assigned is None:
                for oid in pool[pid]:
                    check()
                    if oid == p.target:
                        continue
                    for peer in reserved.get(oid, []):
                        if (
                            peer in fixed
                            and payments[peer].assigned is None
                            and p.target in pool[peer]
                        ):
                            flag(
                                pid,
                                "possible_swap",
                                other_payment=peer,
                                alternative=oid,
                                affects_total=pid in moving,
                            )
                            break
                    else:
                        continue
                    break
            continue
        choices[pid] = sorted(o for o in pool[pid] if o not in reserved)
        flag(pid, "missing_link", occupied=[o for o in pool[pid] if o in reserved])
        candidates = findings[-1]["candidates"]
        for oid in choices[pid]:
            check()
            o = orders[oid]
            lag = (p.time - o.time).total_seconds()
            eligible[oid] = o.city
            candidates.append(
                dict(
                    order_id=oid,
                    city=o.city,
                    lag_seconds=lag,
                    reasons=[
                        "same_merchant",
                        "equal_amount",
                        "within_window",
                        "unassigned",
                    ],
                )
            )
        if not choices[pid]:
            conflicts.add("no_candidate")

    visible = {pid: payments[pid].amount for pid in kept if pid in scope}
    return dict(
        findings=sorted(findings, key=lambda f: (f["payment_id"], f["kind"])),
        conflicts=sorted(conflicts),
        choices=choices,
        fixed=fixed,
        cities={**eligible, **{oid: orders[oid].city for oid in fixed.values()}},
        amounts=visible,
        duplicate_preview=sorted(copies),
        unsettled_cities=unsettled,
        swap_cities=swap_cities,
        coverage=dict(
            captures=len(scope),
            joined=sum(payments[i].target in orders for i in scope),
            raw_paise=sum(payments[i].amount for i in scope),
            preview_paise=sum(visible.values()),
        ),
    )
