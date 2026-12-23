"""Read the allowlisted observed layers. Load target columns separately for loss and validation."""

import csv
from math import log1p

from .freeze import location, prepared, verify_frozen
from .features import race_examples, receipt_examples
from .projections import eligible

PARTS = ("train", "validation")


def read(folder, part, prefix=""):
    if part not in PARTS:
        raise ValueError("Held-out data is sealed for S09")
    with (folder / (prefix + part + ".csv")).open(newline="") as f:
        return list(csv.DictReader(f))


def verify_inputs(source, seed, task):
    if not eligible(source, task):
        raise ValueError("Unsupported source and task")
    manifest = verify_frozen(source, seed, training=True)
    if task not in manifest["tasks"] or (
        source == "synthetic" and manifest["version"] != "research-v1"
    ):
        raise ValueError("Unexpected frozen task")
    return location(source, seed)


def examples(source, seed):
    racing = source == "rel-f1"
    root = verify_inputs(
        source, seed, "historical_constructor" if racing else "receipt_link"
    )
    observed = root / "observed"
    orders = []
    events = []
    keys = set()
    datasets = []
    last_day = None
    for part in PARTS:
        batch = read(observed, part)
        current = {r["event"] for r in batch}
        first = min(r["day"] for r in batch)
        if (
            keys & current
            or len(current) != len(batch)
            or (last_day and first <= last_day)
        ):
            raise ValueError("Duplicate key or overlapping chronology")
        keys.update(current)
        last_day = max(r["day"] for r in batch)
        events.extend(batch)
        if racing:
            built = race_examples(events)
        else:
            orders.extend(read(observed, part, "orders-"))
            built = receipt_examples(orders, events)
        datasets.append([r for r in built if r["event"] in current])
    return datasets


def targets(source, seed, part):
    if source == "rel-f1":
        rows = read(prepared(source, seed) / "private_truth", part)
        answers = {r["row_id"]: r["constructor_id"] for r in rows}
        labels = {}
    else:
        rows = read(location(source, seed) / "private_truth", part)
        answers = {r["event"]: r["link"] for r in rows if r["kind"] == "missing"}
        labels = {r["event"]: r["kind"] for r in rows}
    return answers, labels


def amount_sets(source, seed):
    root = verify_inputs(source, seed, "shared_amount")
    parts = []
    for part in PARTS:
        rows = read(root / "shared_observed", part)
        if any(set(r) != {"event", "amount"} for r in rows):
            raise ValueError("Unexpected amount feature")
        parts.append(
            [dict(event=r["event"], values=[log1p(int(r["amount"]))]) for r in rows]
        )
    # Frozen, source-specific upper whisker computed from training amounts only.
    from statistics import quantiles

    lo, _, hi = quantiles([r["values"][0] for r in parts[0]], n=4)
    for part in parts:
        for row in part:
            row["rule"] = int(row["values"][0] > hi + 1.5 * (hi - lo))
    labels = {
        r["event"]: r["kind"]
        for r in read(root / "private_truth", "validation", "shared-")
    }
    return *parts, labels
