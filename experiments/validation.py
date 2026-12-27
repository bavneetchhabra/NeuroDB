"""Validation metrics. IDs and original row position never break feature ties."""

from math import ceil, isfinite
from statistics import mean, median


def at_budget(labels, scores, rate=0.05):
    from sklearn.metrics import average_precision_score

    if (
        not 0 < rate <= 1
        or len(labels) != len(scores)
        or not labels
        or not any(labels)
        or not all(isfinite(v) for v in scores)
    ):
        raise ValueError("Incomplete validation scores")
    n = ceil(len(labels) * rate)
    threshold = sorted(scores, reverse=True)[n - 1]
    fraction = (n - sum(v > threshold for v in scores)) / sum(
        v == threshold for v in scores
    )
    weights = [
        1.0 if s > threshold else fraction if s == threshold else 0.0 for s in scores
    ]
    hits = sum(w for label, w in zip(labels, weights) if label)
    errors = {}
    for kind in sorted(set(labels) - {""}):
        count = labels.count(kind)
        tp = sum(w for k, w in zip(labels, weights) if k == kind)
        errors[kind] = dict(
            tp=tp, fn=count - tp, fp=n - tp, tn=len(labels) - count - n + tp
        )
    return (
        dict(
            budget=n,
            threshold=float(threshold),
            boundary_share=fraction,
            precision=hits / n,
            recall=hits / sum(bool(x) for x in labels),
            average_precision=float(
                average_precision_score([bool(k) for k in labels], scores)
            ),
            false_positives=n - hits,
            by_error=errors,
        ),
        weights,
    )


def rank_credit(keys, scores, target):
    if (
        len(keys) != len(scores)
        or len(set(keys)) != len(keys)
        or not all(isfinite(x) for x in scores)
    ):
        raise ValueError("Malformed ranking")
    if target not in keys:
        return (0.0, 0.0, 0.0, 0.0)
    score = scores[keys.index(target)]
    first = 1 + sum(s > score for s in scores)
    count = sum(s == score for s in scores)
    ranks = range(first, first + count)
    return (
        1.0,
        float(first == 1) / count,
        sum(i <= 3 for i in ranks) / count,
        mean(1 / i for i in ranks),
    )


def ranking(rows, scores, answers):
    from collections import defaultdict

    if not rows:
        raise ValueError("No ranking queries")
    groups = defaultdict(list)
    for row, values in zip(rows, scores, strict=True):
        credit = rank_credit(row["candidates"], list(values), answers[row["event"]])
        size = len(values)
        groups[str(size) if size < 4 else "4+"].append(credit)

    def stats(credits):
        return dict(
            n=len(credits),
            **dict(
                zip(("coverage", "top1", "recall3", "mrr"), map(mean, zip(*credits)))
            )
        )

    return dict(
        **stats([credit for group in groups.values() for credit in group]),
        by_size={k: stats(v) for k, v in groups.items()}
    )


def regression(truth, estimate):
    pairs = list(zip(truth, estimate, strict=True))
    if not pairs or any(
        not (isfinite(t) and isfinite(p) and t > 0 and p >= 0) for t, p in pairs
    ):
        raise ValueError("Invalid runtime estimate")
    return dict(
        mae_ms=mean(abs(t - p) for t, p in pairs),
        q_error=median(max(t, p, 0.1) / max(min(t, p), 0.1) for t, p in pairs),
    )
