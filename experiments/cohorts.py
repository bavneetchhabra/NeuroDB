"""Freeze independent synthetic observations, controlled errors and evaluator-only truth."""

import csv
from collections import defaultdict, Counter
from random import Random
from statistics import median
from datetime import date

from apps.api.neurodb.synthetic import OFFLINE_VERSION as VERSION, generate
from .dashboard import SPLITS
from .projections import history, scramble, amount_inputs


def write(file, rows):
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("x", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def period(stamp):
    day = (stamp.date() - date(2026, 10, 1)).days
    if not 0 <= day < 90:
        raise ValueError("Unexpected synthetic time")
    return SPLITS[0 if day < 54 else 1 if day < 72 else 2]


def corrupt(orders, payments, seed, rate=5):
    """Partition first. A missing link, retry, swap and amount error never overlap."""
    rng = Random(seed)
    original = {p["event"]: p for p in payments}
    visible = {k: dict(row) for k, row in original.items()}
    by_id = {o["link"]: o for o in orders}
    if len(by_id) != len(orders) or len(original) != len(payments):
        raise ValueError("Duplicate synthetic keys")
    occupied = {p["link"] for p in payments}
    if len(occupied) != len(payments) or not occupied <= by_id.keys():
        raise ValueError("Unknown or reused synthetic order")

    def group(row):
        return row["merchant"], row["amount"], row["day"]

    rivals = defaultdict(list)
    for order in orders:
        if order["link"] not in occupied:
            rivals[group(order)].append(order)

    def plausible(payment, order):
        return (
            group(payment) == group(order)
            and 0 <= payment["minute"] - order["minute"] <= 30
        )

    if any(not plausible(p, by_id[p["link"]]) for p in payments):
        raise ValueError("Incompatible clean order")
    target = len(payments) // 100
    keys = list(original)
    rng.shuffle(keys)
    truth = {}

    def change(k, kind):
        if k in truth:
            raise ValueError("Overlapping errors")
        truth[k] = dict(
            event=k, kind=kind, link=original[k]["link"], amount=original[k]["amount"]
        )

    # Reserve plausible swaps first, including both directions, in a single day.
    buckets = defaultdict(list)
    for k in keys:
        p = original[k]
        if len(truth) + 2 > target:
            break
        pool = buckets[group(p)]
        other = next(
            (
                j
                for j in pool
                if plausible(p, by_id[original[j]["link"]])
                and plausible(original[j], by_id[p["link"]])
            ),
            None,
        )
        if other is None:
            pool.append(k)
        else:
            pool.remove(other)
            change(k, "swap")
            change(other, "swap")
            visible[k]["link"], visible[other]["link"] = (
                visible[other]["link"],
                visible[k]["link"],
            )
    remaining = [k for k in keys if k not in truth]
    remaining.sort(
        key=lambda k: not any(
            plausible(original[k], o) for o in rivals[group(original[k])]
        )
    )
    missing = len(keys) * rate // 100
    for k in remaining[:missing]:
        change(k, "missing")
        visible[k]["link"] = ""
    remaining = remaining[missing:]
    rng.shuffle(remaining)
    for k in remaining[:target]:
        new = f"{rng.getrandbits(96):024x}"
        if new in visible:
            raise ValueError("Repeated row ID")
        visible[new] = dict(visible[k], event=new)
        truth[new] = dict(
            event=new,
            kind="retry",
            link=original[k]["link"],
            amount=original[k]["amount"],
        )
    for k in remaining[target : 2 * target]:
        change(k, "amount")
        visible[k]["amount"] *= 10
    rows = list(visible.values())
    rng.shuffle(rows)
    return rows, list(truth.values())


def check_edges(rows):
    masked = {r["event"] for r in rows if not r["link"]}
    if len(rows) != len({r["event"] for r in rows}):
        raise ValueError("Duplicated event ID")
    cutoff = sorted(r["day"] for r in rows)[len(rows) // 2]
    edges = history(rows, cutoff)
    allowed = {r["event"] for r in rows if r["link"] and r["day"] < cutoff}
    nodes = {v for edge in edges for kind, v in edge if kind == "event"}
    if nodes != allowed or nodes & masked or any((b, a) not in edges for a, b in edges):
        raise ValueError("Hidden, reverse or future edge")
    randomized = scramble(rows, 718, ["event", "link"])
    if len(history(randomized, cutoff)) != len(edges):
        raise ValueError("Edge structure depends on identifiers")
    if "amount" in rows[0] and amount_inputs(randomized) != amount_inputs(rows):
        raise ValueError("Feature depends on identifiers")


def profile(rows):
    days = [row["day"] for row in rows]
    data = dict(
        first=min(days),
        last=max(days),
        count=len(rows),
        missing=sum(not row["link"] for row in rows),
        groups=len({row["link"] for row in rows if row["link"]}),
    )
    if "amount" in rows[0]:
        amounts = [int(row["amount"]) for row in rows]
        data.update(
            min_amount=min(amounts),
            median_amount=median(amounts),
            max_amount=max(amounts),
        )
    return data


def shared(rows, seed, root, part):
    """Same 1% multiplication task, independent of the primary link/retry stress test."""
    rng = Random(seed)
    indices = rng.sample(range(len(rows)), len(rows) // 100)
    changed = set(indices)
    observed = [
        dict(event=r["event"], amount=r["amount"] * (10 if i in changed else 1))
        for i, r in enumerate(rows)
    ]
    labels = [dict(event=rows[i]["event"], kind="amount") for i in indices]
    rng.shuffle(observed)
    write(root / "shared_observed" / (part + ".csv"), observed)
    write(root / "private_truth" / ("shared-" + part + ".csv"), labels)
    if amount_inputs(observed) != amount_inputs(
        scramble(observed, seed + 1, ["event"])
    ):
        raise ValueError("ID leakage")
    return len(labels)


def synthetic(root, seed, count=10000):
    customers, orders, payments = generate(seed, count, offline=True)
    write(
        root / "clean/customers.csv",
        [dict(customer=k, city=city) for k, city in customers],
    )

    def event(stamp):
        return dict(day=stamp.date().isoformat(), minute=stamp.hour * 60 + stamp.minute)

    summary = dict(
        source="synthetic",
        version=VERSION,
        seed=seed,
        orders=count,
        payments=len(payments),
        splits={},
        masked={},
        errors={},
        profiles={},
        shared={},
        stress={},
    )
    locations = {k: period(stamp) for k, _, _, _, stamp, _ in orders}
    if any(locations[link] != period(stamp) for _, _, _, stamp, _, link in payments):
        raise ValueError("Cross-partition order")
    for i, part in enumerate(SPLITS):
        path = part + ".csv"
        subset = [
            dict(link=k, customer=c, merchant=m, city=city, amount=a, **event(t))
            for k, c, m, city, t, a in orders
            if period(t) == part
        ]
        clean = [
            dict(event=k, merchant=m, reference=ref, amount=a, link=link, **event(t))
            for k, m, ref, t, a, link in payments
            if period(t) == part
        ]
        write(root / "clean" / path, clean)
        write(root / "observed" / ("orders-" + path), subset)
        write(
            root / "private_truth" / ("links-" + path),
            [dict(event=p["event"], link=p["link"]) for p in clean],
        )
        for rate in (1, 5, 15):
            rows, truth = corrupt(subset, clean, seed * 100 + i, rate)
            check_edges(rows)
            hidden = {r["reference"] for r in rows if not r["link"]}
            if any(r["reference"] in hidden and r["link"] for r in rows):
                raise ValueError("Retry reveals masked target")
            if any(locations[r["link"]] != part for r in rows if r["link"]):
                raise ValueError("Swap crosses split")
            counts = dict(Counter(t["kind"] for t in truth))
            suffix = path if rate == 5 else f"stress-{rate}-" + path
            write(root / "observed" / suffix, rows)
            write(root / "private_truth" / suffix, truth)
            summary["stress"][suffix] = dict(
                base=len(clean),
                errors=counts,
                rates_pct={k: 100 * n / len(clean) for k, n in counts.items()},
            )
            if rate == 5:
                summary["splits"][part] = len(rows)
                summary["masked"][part] = counts["missing"]
                summary["errors"][part] = counts
                summary["profiles"][part] = profile(rows)
        summary["shared"][part] = shared(clean, seed * 100 + i, root, part)
    return summary
