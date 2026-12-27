"""Observed-only, time-aware inputs. Keys are for joins and grouping, never numerical features."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from itertools import groupby
from math import log1p

from .ranking import pair_inputs

ANOMALY_FIELDS = (
    "log_amount",
    "missing_link",
    "lag_minutes",
    "unknown_lag",
    "price_disagreement",
    "same_reference",
    "prior_merchant",
    "recent_30m",
    "prior_price",
)


def stamp(r):
    return datetime.fromisoformat(r["day"]) + timedelta(minutes=int(r["minute"]))


def validate_fields(record, allowed):
    if set(record) != set(allowed):
        raise ValueError("Unexpected model input fields")


def receipt_examples(orders, events, *, projection=False):
    # Index only observed orders. Future observations never reserve a candidate.
    lookup = {}
    buckets = defaultdict(list)
    for o in orders:
        validate_fields(
            o,
            [
                "link",
                *([] if projection else ["customer"]),
                "merchant",
                "city",
                "amount",
                "day",
                "minute",
            ],
        )
        when = stamp(o)
        if o["link"] in lookup:
            raise ValueError("Repeated order")
        lookup[o["link"]] = (when, o)
        buckets[o["merchant"], o["amount"]].append((when, o["link"]))
    for values in buckets.values():
        values.sort()
    occupied = set()
    seen_refs = Counter()
    activity = defaultdict(list)
    price = Counter()
    result = []
    window = timedelta(minutes=30)
    for now, batch in groupby(sorted(events, key=stamp), key=stamp):
        rows = list(batch)
        for p in rows:
            validate_fields(
                p, ["event", "merchant", "reference", "amount", "link", "day", "minute"]
            )
            if p["link"]:
                occupied.add(p["link"])
            seen_refs[p["merchant"], p["reference"]] += 1
        for p in rows:
            vendor, amount = p["merchant"], p["amount"]
            key = vendor, amount
            history = activity[vendor]
            times = buckets[key]
            low = bisect_left(times, now - window, key=lambda x: x[0])
            high = bisect_right(times, now, key=lambda x: x[0])
            pool = [(t, k) for t, k in times[low:high] if k not in occupied]
            pool = pool if not p["link"] else []
            ids = [k for _, k in pool]
            lags = [(now - t).total_seconds() / 60 for t, _ in pool]
            match = lookup.get(p["link"])
            visible = match and match[0] <= now
            lag = (now - match[0]).total_seconds() / 60 if visible else 0
            mismatch = bool(
                visible
                and (match[1]["amount"] != amount or match[1]["merchant"] != vendor)
            )
            duplicate = seen_refs[vendor, p["reference"]] > 1
            missing = not p["link"]
            # Flag the entire repeated-reference group instead of guessing which ID came first.
            rule = int(
                mismatch or duplicate or (not missing and (not visible or lag > 30))
            ) * 2 + int(missing)
            values = [
                log1p(int(amount)),
                int(missing),
                lag,
                int(not visible),
                int(mismatch),
                int(duplicate),
                log1p(len(history)),
                len(history) - bisect_left(history, now - window),
                log1p(price[key]),
            ]
            result.append(
                dict(
                    event=p["event"],
                    values=values,
                    rule=rule,
                    missing=missing,
                    candidates=ids,
                    baseline=[-v for v in lags],
                    pairs=pair_inputs(now, int(amount), lags),
                )
            )
        for p in rows:
            activity[p["merchant"]].append(now)
            price[p["merchant"], p["amount"]] += 1
    return result
