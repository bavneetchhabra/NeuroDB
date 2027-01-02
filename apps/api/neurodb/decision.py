"""Choose the next receipt on independent groups of competing payments."""

from collections import defaultdict
from .proof import Incomplete, possible, restrict, span, summarize, totals


def questions(case):
    """Retain only receipts with multiple globally feasible answers."""
    if case["state"] != "complete":
        return {}
    available = {}
    for group in case["groups"]:
        for pid, options in possible(group).items():
            if len(options) > 1 and pid in case["amounts"]:
                available[pid] = options
    return dict(sorted(available.items()))


def spread(values):
    return max(values) - min(values)


def partition(rows, pid):
    """Split listed (matching, city total) rows by one payment's answer."""
    parts = defaultdict(list)
    for row in rows:
        parts[row[0][pid]].append(row)
    return parts.values()


def width(rows):
    return spread([value for _, value in rows])


def remaining(case, city, check):
    """For each receipt, its group's width now and after every feasible answer.

    Other components have the same width before and after a local check.
    """
    available = questions(case)
    result = {}
    for group in case["groups"] if available else ():
        check()
        if "options" in group:
            options = group["options"]
            now = span(case, options, city, check)
            for pid in options.keys() & available.keys():
                # A certain city total cannot narrow further.
                result[pid] = now, [
                    span(
                        case,
                        {
                            p: [oid] if p == pid else [o for o in opts if o != oid]
                            for p, opts in options.items()
                        },
                        city,
                        check,
                    )
                    if now
                    else 0
                    for oid in available[pid]
                ]
            continue
        rows = [(m, totals(case, m)[city]) for m in group["matches"]]
        now = width(rows)
        for pid in group["payments"]:
            if pid in available:
                result[pid] = now, [width(part) for part in partition(rows, pid)]
    return result


def guarantees(widths):
    impact = {pid: now - max(after) for pid, (now, after) in widths.items()}
    best = min(
        (p for p in impact if impact[p] > 0),
        key=lambda p: (-impact[p], p),
        default=None,
    )
    return impact, best


def scores(case, city, check=lambda: None):
    """One-check guarantees. The S09 evaluation replays this policy unchanged."""
    return guarantees(remaining(case, city, check))


def two_checks(case, city, check):
    """Reduction guaranteed by each first receipt followed by the best second one."""
    result = {}
    for group in case["groups"]:
        # A group solved without a list keeps its one-check scores only.
        if "matches" not in group:
            continue
        rows = [(m, totals(case, m)[city]) for m in group["matches"]]
        now = width(rows)
        asked = [p for p in group["payments"] if p in case["amounts"]]
        for first in asked if now else ():
            worst = 0
            for part in partition(rows, first):
                check()
                worst = max(
                    worst, min(max(map(width, partition(part, p))) for p in asked)
                )
            result[first] = now - worst
    return result


def recommend(case, city, check=lambda: None):
    """Suggest a receipt whenever the city total is uncertain.

    Prefer a one-check guarantee, then a two-check guarantee, then the largest
    mean reduction over the feasible answers. The mean is not a probability.
    """
    widths = remaining(case, city, check)
    impact, best = guarantees(widths)
    if best is not None:
        return impact, dict(payment_id=best, basis="one_check")
    open_ = {p: now - sum(after) / len(after) for p, (now, after) in widths.items() if now}
    if not open_:
        return impact, None
    ahead = two_checks(case, city, check)
    pid = min(open_, key=lambda p: (-ahead.get(p, 0), -open_[p], -widths[p][0], p))
    if ahead.get(pid, 0) > 0:
        return impact, dict(
            payment_id=pid, basis="two_checks", two_check_paise=ahead[pid]
        )
    return impact, dict(payment_id=pid, basis="average")


def after_receipt(case, city, pid, order, check=lambda: None):
    """One hypothetical observation. Keep the saved groups untouched."""
    if case["state"] != "complete" or order not in questions(case).get(pid, ()):
        raise Incomplete("contradictory_receipt")
    groups = restrict(case["groups"], {pid: order}, check)
    return summarize(dict(case, groups=groups), city, False, check)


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
