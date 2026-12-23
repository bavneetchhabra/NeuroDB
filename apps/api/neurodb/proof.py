"""ProofDB. Enumerate local matchings and page the exact Cartesian product lazily."""

from collections import Counter, defaultdict
from math import prod
from time import monotonic

from .quality import inspect_case

RULES = [
    "Each genuine payment covers one order. An order can stay unpaid.",
    "Merchant and paise must match. Capture follows creation by 0–30 minutes inclusive.",
    "Keep existing links and only the first identical provider retry, ordered by ID.",
    "Orders cannot be shared. City comes from the order after matching.",
]
LIMIT = 256
MAX_MISSING = 20
MAX_SAFE = 2**53 - 1


class Incomplete(Exception):
    pass


def components(choices):
    neighbours = defaultdict(set)
    for pid, options in choices.items():
        for oid in options:
            neighbours[oid].add(pid)
    remaining = set(choices)
    while remaining:
        stack = [min(remaining)]
        group = []
        while stack:
            pid = stack.pop()
            if pid in remaining:
                remaining.remove(pid)
                group.append(pid)
                for oid in choices[pid]:
                    stack.extend(neighbours.pop(oid, ()))
        yield sorted(group, key=lambda i: (len(choices[i]), i))


def enumerate_group(group, choices, check):
    used, links, matches = set(), {}, []

    def visit(index):
        check()
        if index == len(group):
            matches.append(links.copy())
            return
        pid = group[index]
        for oid in choices[pid]:
            if oid not in used:
                used.add(oid)
                links[pid] = oid
                visit(index + 1)
                used.remove(oid)
                del links[pid]

    visit(0)
    if not matches:
        raise Incomplete("no_matching")
    return matches


def totals(case, links):
    values = Counter()
    for pid, oid in links.items():
        if pid in case["amounts"]:
            values[case["cities"][oid]] += case["amounts"][pid]
    return values


def world(case, index):
    # Last component varies fastest. No global list, even for 256**20 worlds.
    links = {}
    for group in reversed(case["groups"]):
        index, digit = divmod(index, len(group["matches"]))
        links.update(group["matches"][digit])
    values = totals(case, {**case["fixed"], **links})
    return dict(
        links=dict(sorted(links.items())),
        cities=dict(values),
        total_paise=sum(values.values()),
    )


def summarize(case, city, ledger, check):
    base = totals(case, case["fixed"])
    low, high = base.copy(), base.copy()
    witnesses = [{}, {}]
    possible = defaultdict(set)
    for group in case["groups"]:
        check()
        rows = [totals(case, m) for m in group["matches"]]
        for name in set().union(*rows):
            low[name] += min(row[name] for row in rows)
            high[name] += max(row[name] for row in rows)
        if city is not None:
            for witness, pick in zip(witnesses, (min, max)):
                pos = pick(range(len(rows)), key=lambda n: rows[n][city])
                witness.update(group["matches"][pos])
        for match in group["matches"]:
            for pid, oid in match.items():
                possible[pid].add(oid)
    summary = dict(
        scenario_count=str(prod(len(g["matches"]) for g in case["groups"])),
        assumptions=RULES,
        ranges={k: [low[k], high[k]] for k in sorted(high)},
    )
    if city is not None:
        summary.update(min_paise=low[city], max_paise=high[city], witnesses=witnesses)
    if ledger:
        entries = []
        for pid, amount in case["amounts"].items():
            check()
            opts = {case["fixed"][pid]} if pid in case["fixed"] else possible[pid]
            names = sorted({case["cities"][oid] for oid in opts})
            entries.append(
                dict(
                    payment_id=pid,
                    amount_paise=amount,
                    cities=names,
                    definite=len(names) == 1,
                )
            )
        summary["ledger"] = entries
    check()
    return summary


def restrict(groups, receipts):
    """Filter exact matchings by supplied evidence, keeping the input case intact."""
    pending = set(receipts)
    result = []
    for group in groups:
        keys = set(group["payments"]) & pending
        pending -= keys
        matches = [
            m for m in group["matches"] if all(m[k] == receipts[k] for k in keys)
        ]
        if not matches:
            raise Incomplete("contradictory_receipt")
        result.append(dict(group, matches=matches))
    if pending:
        raise Incomplete("contradictory_receipt")
    return result


def analyze(
    orders,
    payments,
    start,
    end,
    city=None,
    ledger=False,
    seconds=2,
    complete=True,
    receipts=None,
    merchant=None,
):
    deadline = monotonic() + seconds

    def check():
        if monotonic() >= deadline:
            raise Incomplete("deadline")

    case = dict(findings=[], conflicts=[], groups=[])
    try:
        if not complete:
            raise Incomplete("truncated_input")
        case = inspect_case(orders, payments, start, end, check, merchant)
        case["groups"] = []
        choices = case["choices"]
        if any(n > MAX_SAFE for n in case["coverage"].values()) or any(
            f["evidence"].get(k, 0) > MAX_SAFE
            for f in case["findings"]
            for k in ("order_amount_paise", "amount_paise")
        ):
            case = dict(findings=[], conflicts=[])
            raise Incomplete("unsafe_amount")
        if case["conflicts"]:
            raise Incomplete(case["conflicts"][0])
        if sum(len(opts) > 1 for opts in choices.values()) > MAX_MISSING:
            raise Incomplete("payment_limit")
        for group in components(choices):
            check()
            count = prod(len(choices[i]) for i in group)
            if count > LIMIT:
                raise Incomplete("combination_limit")
            # A connected component may also contain many forced links.
            if len(group) > LIMIT:
                raise Incomplete("no_matching")
            matches = enumerate_group(group, choices, check)
            case["groups"].append(
                dict(payments=group, combinations=count, matches=matches)
            )
        if receipts:
            case["groups"] = restrict(case["groups"], receipts)
        feasible = {
            (pid, oid)
            for g in case["groups"]
            for m in g["matches"]
            for pid, oid in m.items()
        }
        for finding in case["findings"]:
            for option in finding["candidates"]:
                option["feasible"] = (
                    finding["payment_id"],
                    option["order_id"],
                ) in feasible
        summary = summarize(case, city, ledger, check)
        case.update(state="complete", conditional=summary)
    except Incomplete as exc:
        reason = str(exc)
        case["state"] = (
            "too_large"
            if reason in ("payment_limit", "combination_limit")
            else "unresolved"
        )
        if reason not in case["conflicts"]:
            case["conflicts"].append(reason)
        case["groups"] = []
        for f in case["findings"]:
            for c in f["candidates"]:
                c.pop("feasible", None)
    return case
