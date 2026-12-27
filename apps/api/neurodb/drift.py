"""Small training summaries. No reference observations are exported."""

from bisect import bisect_right
from collections import Counter
from statistics import mean, median
from .receipt_features import ANOMALY_FIELDS
from .ranking import PAIR_FIELDS

MINIMUM = 30
WARNING = 0.25


def series(rows):
    values = {
        key: [r["values"][j] for r in rows] for j, key in enumerate(ANOMALY_FIELDS)
    }
    pairs = [pair for row in rows for pair in row["pairs"]]
    values.update(
        {"pair." + key: [r[j] for r in pairs] for j, key in enumerate(PAIR_FIELDS)}
    )
    return values


def summary(xs):
    ordered = sorted(xs)
    cuts = sorted({ordered[(len(xs) - 1) * i // 10] for i in range(11)})
    return dict(
        n=len(xs),
        mean=mean(xs),
        median=median(xs),
        low=min(xs),
        high=max(xs),
        cuts=cuts,
        cdf=[bisect_right(ordered, t) / len(xs) for t in cuts],
    )


def activity(events):
    n = len(events)
    counts = Counter(x["merchant"] for x in events)
    slots = Counter(int(e["minute"]) // 360 for e in events)
    refs = Counter((e["merchant"], e["reference"]) for e in events)
    copies = Counter(
        (
            e["merchant"],
            e["reference"],
            e["day"],
            int(e["minute"]),
            int(e["amount"]),
            e["link"],
        )
        for e in events
    )
    return dict(
        captures_per_active_day=n / len({e["day"] for e in events}),
        largest_merchant_share=max(counts.values()) / n,
        reused_reference_rate=sum(v for v in refs.values() if v > 1) / n,
        exact_retry_rate=(n - len(copies)) / n,
        **{f"utc_{k * 6:02d}_{k * 6 + 6:02d}_share": slots[k] / n for k in range(4)},
    )


def reference(rows, events):
    hours = series(rows)["pair.order_hour"]
    return dict(
        hours=[hours.count(i) / len(hours) for i in range(24)],
        features={k: summary(xs) for k, xs in series(rows).items()},
        activity=activity(events),
    )


def compare(rows, events, training):
    result = []
    for key, xs in series(rows).items():
        ref = training["features"][key]
        vals = sorted(xs)
        gap = None
        if min(len(vals), ref["n"]) >= MINIMUM:
            if key.endswith("order_hour"):
                gap = (
                    sum(
                        abs(vals.count(h) / len(vals) - training["hours"][h])
                        for h in range(24)
                    )
                    / 2
                )
            else:
                gap = max(
                    abs(bisect_right(vals, t) / len(vals) - p)
                    for t, p in zip(ref["cuts"], ref["cdf"], strict=True)
                )
        result.append(
            dict(
                feature=key,
                n=len(vals),
                training_n=ref["n"],
                training=ref["mean"],
                uploaded=mean(vals) if vals else None,
                gap=gap,
                warning=gap is not None and gap >= WARNING,
            )
        )
    for k, v in activity(events).items():
        ref = training["activity"][k]
        gap = (
            (abs(v - ref) / ref if k == "captures_per_active_day" else abs(v - ref))
            if len(events) >= MINIMUM
            else None
        )
        result.append(
            dict(
                feature=k,
                n=len(events),
                training_n=training["features"]["log_amount"]["n"],
                training=ref,
                uploaded=v,
                gap=gap,
                warning=gap is not None
                and gap >= (0.5 if k == "captures_per_active_day" else 0.15),
            )
        )
    return result
