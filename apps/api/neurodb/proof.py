"""ProofDB. Exact bounds per group of competing payments.

Small groups keep every local matching, paged lazily as a Cartesian product.
Larger groups keep their feasible links and solve an assignment for each endpoint.
"""

from collections import Counter, defaultdict
from math import prod
from time import monotonic

from .matching import assign, supported
from .quality import inspect_case

RULES = [
    "Each genuine payment covers one order. An order can stay unpaid.",
    "Merchant and paise must match. Capture follows creation by 0–30 minutes inclusive.",
    "Keep existing links and only the first identical provider retry, ordered by ID.",
    "Orders cannot be shared. City comes from the order after matching.",
]
LIMIT = 256  # Local matchings stored for one group.
MAX_LISTED = 20  # Ambiguous payments in a case whose mappings can be paged.
MAX_SAFE = 2**53 - 1


class Incomplete(Exception):
    pass


def timer(seconds):
    deadline = monotonic() + seconds

    def check():
        if monotonic() >= deadline:
            raise Incomplete("deadline")

    return check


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


def possible(group):
    """Orders each payment takes in at least one local matching."""
    if "options" in group:
        return group["options"]
    return {
        pid: sorted({m[pid] for m in group["matches"]}) for pid in group["payments"]
    }


def solve_group(group, options, check):
    links = assign(options, lambda pid, oid: 0, check)
    if links is None:
        raise Incomplete("no_matching")
    return dict(payments=group, options=supported(options, links, check))


def endpoint(case, options, city, high, check):
    """One assignment with the lowest or highest total for a city.

    A group shares one amount, so its city total only depends on how many
    payments inside the report use an order from that city.
    """

    def cost(pid, oid):
        return int(pid in case["amounts"] and (case["cities"][oid] == city) != high)

    links = assign(options, cost, check)
    if links is None:
        raise Incomplete("no_matching")
    return links


def span(case, options, city, check):
    low, high = (
        totals(case, endpoint(case, options, city, side, check))[city]
        for side in (False, True)
    )
    return high - low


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
    withheld = case.get("unsettled_cities", ())
    return dict(
        links=dict(sorted(links.items())),
        cities={k: v for k, v in values.items() if k not in withheld},
        total_paise=sum(values.values()),
    )


def summarize(case, city, ledger, check):
    base = totals(case, case["fixed"])
    low, high = base.copy(), base.copy()
    witnesses = [{}, {}]
    options = {}
    for group in case["groups"]:
        check()
        options.update(possible(group))
        if "options" in group:
            names = {
                case["cities"][oid]
                for pid, orders in group["options"].items()
                if pid in case["amounts"]
                for oid in orders
            }
            for name in names | ({city} - {None}):
                for side, bound in enumerate((low, high)):
                    links = endpoint(case, group["options"], name, bool(side), check)
                    value = totals(case, links)[name]
                    if name in names:
                        bound[name] += value
                    if name == city:
                        witnesses[side].update(links)
            continue
        rows = [totals(case, m) for m in group["matches"]]
        for name in set().union(*rows):
            low[name] += min(row[name] for row in rows)
            high[name] += max(row[name] for row in rows)
        if city is not None:
            for witness, pick in zip(witnesses, (min, max)):
                pos = pick(range(len(rows)), key=lambda n: rows[n][city])
                witness.update(group["matches"][pos])
    withheld = case.get("unsettled_cities", ())
    summary = dict(
        assumptions=RULES,
        ranges={k: [low[k], high[k]] for k in sorted(high) if k not in withheld},
    )
    if case.get("listed", True):
        summary["scenario_count"] = str(prod(len(g["matches"]) for g in case["groups"]))
    if withheld:
        summary["withheld_cities"] = list(withheld)
    if city is not None:
        summary.update(min_paise=low[city], max_paise=high[city], witnesses=witnesses)
    if ledger:
        entries = []
        for pid, amount in case["amounts"].items():
            check()
            opts = {case["fixed"][pid]} if pid in case["fixed"] else options[pid]
            names = case.get("swap_cities", {}).get(pid) or sorted(
                {case["cities"][oid] for oid in opts}
            )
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


def pin(group, receipts, check):
    """Apply receipts to a group without listed matchings."""
    if not receipts:
        return group
    options = group["options"]
    taken = set(receipts.values())
    if len(taken) < len(receipts) or any(
        oid not in options[pid] for pid, oid in receipts.items()
    ):
        raise Incomplete("contradictory_receipt")
    options = {
        pid: [receipts[pid]] if pid in receipts else [o for o in opts if o not in taken]
        for pid, opts in options.items()
    }
    try:
        return solve_group(group["payments"], options, check)
    except Incomplete as exc:
        if str(exc) == "deadline":
            raise
        raise Incomplete("contradictory_receipt")


def restrict(groups, receipts, check=lambda: None):
    """Filter exact matchings by supplied evidence, keeping the input case intact."""
    pending = set(receipts)
    result = []
    for group in groups:
        keys = set(group["payments"]) & pending
        pending -= keys
        if "options" in group:
            result.append(pin(group, {k: receipts[k] for k in keys}, check))
            continue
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
    check = timer(seconds)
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
        # Withhold only totals that a swap across the report boundary could move.
        if city in case["unsettled_cities"]:
            case["conflicts"] = sorted({*case["conflicts"], "possible_swap"})
        if case["conflicts"]:
            raise Incomplete(case["conflicts"][0])
        for group in components(choices):
            check()
            count = prod(len(choices[i]) for i in group)
            # A connected component may also contain many forced links.
            if count > LIMIT or len(group) > LIMIT:
                case["groups"].append(
                    solve_group(group, {pid: choices[pid] for pid in group}, check)
                )
                continue
            matches = enumerate_group(group, choices, check)
            case["groups"].append(
                dict(payments=group, combinations=count, matches=matches)
            )
        # Exact bounds need no list. Page mappings only while people can read them.
        case["listed"] = sum(
            len(opts) > 1 for opts in choices.values()
        ) <= MAX_LISTED and all("matches" in g for g in case["groups"])
        if receipts:
            case["groups"] = restrict(case["groups"], receipts, check)
        feasible = {
            (pid, oid)
            for g in case["groups"]
            for pid, orders in possible(g).items()
            for oid in orders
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
        case["state"] = "unresolved"
        if reason not in case["conflicts"]:
            case["conflicts"].append(reason)
        case["groups"] = []
        for f in case["findings"]:
            for c in f["candidates"]:
                c.pop("feasible", None)
    return case
