"""One-question minimax scoring on independent, fully enumerated components."""

from collections import defaultdict
from .proof import Incomplete, restrict, summarize, totals


def questions(case):
    """Retain only receipts with multiple globally feasible answers."""
    if case["state"] != "complete":
        return {}
    available = {}
    for group in case["groups"]:
        for pid in group["payments"]:
            options = sorted({m[pid] for m in group["matches"]})
            if len(options) > 1 and pid in case["amounts"]:
                available[pid] = options
    return dict(sorted(available.items()))


def scores(case, city):
    """Other components have the same width before and after a local check."""
    available = questions(case)
    if not available:
        return {}, None
    impact = {}
    for group in case["groups"]:
        values = [totals(case, m)[city] for m in group["matches"]]
        width = max(values) - min(values)
        for pid in group["payments"]:
            if pid not in available:
                continue
            outcomes = defaultdict(list)
            for m, value in zip(group["matches"], values):
                outcomes[m[pid]].append(value)
            worst = max(max(v) - min(v) for v in outcomes.values())
            impact[pid] = width - worst
    best = min(
        (p for p in impact if impact[p] > 0),
        key=lambda p: (-impact[p], p),
        default=None,
    )
    return impact, best


def after_receipt(case, city, pid, order):
    """One hypothetical observation. Keep the saved groups untouched."""
    if case["state"] != "complete" or order not in questions(case).get(pid, ()):
        raise Incomplete("contradictory_receipt")
    groups = restrict(case["groups"], {pid: order})
    return summarize(dict(case, groups=groups), city, False, lambda: None)


def endpoints(case, city):
    """Return full totals for the two original endpoint witnesses."""
    summary = case["conditional"]
    result = []
    for links in summary["witnesses"]:
        amounts = totals(case, {**case["fixed"], **links})
        result.append(
            dict(
                links=dict(sorted(links.items())),
                total_paise=amounts[city],
                cities={p: case["cities"][o] for p, o in links.items()},
            )
        )
    return result
