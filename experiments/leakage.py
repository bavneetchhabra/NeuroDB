"""T23. Recompute actual feature vectors after remapping identifiers and shuffling all input rows."""

from collections import Counter, defaultdict
from random import Random

from .features import race_examples, receipt_examples
from .freeze import SEEDS
from .training_data import read, verify_inputs, PARTS


def compare(original, changed, ids):
    def signature(r):
        pairs = Counter(
            (tuple(v), score)
            for v, score in zip(r["pairs"], r["baseline"], strict=True)
        )
        return (r.get("values"), r.get("rule"), len(r["candidates"]), pairs)

    first = {ids[r["event"]]: signature(r) for r in original}
    second = {r["event"]: signature(r) for r in changed}
    if first != second:
        raise ValueError("Features changed when identifiers and input order changed")


def audit(source, seed):
    race = source == "rel-f1"
    folder = (
        verify_inputs(
            source, seed, "historical_constructor" if race else "receipt_link"
        )
        / "observed"
    )
    events = [r for part in PARTS for r in read(folder, part)]
    orders = (
        [] if race else [r for part in PARTS for r in read(folder, part, "orders-")]
    )
    groups = defaultdict(set)
    for event in events:
        key = event["race"] if race else (event["merchant"], event["reference"])
        groups[key].add(bool(event["link"]))
    if any(len(s) > 1 for s in groups.values()):
        raise ValueError("A masked event has a visible sibling")
    rng = Random(seed + 6431)
    mappings = defaultdict(dict)

    def replace(rows):
        result = []
        for r in rows:
            altered = dict(r)
            for field in (
                "event",
                "race",
                "driver",
                "merchant",
                "customer",
                "link",
                "reference",
            ):
                if r.get(field):
                    altered[field] = mappings[field].setdefault(
                        r[field], str(rng.getrandbits(128))
                    )
            result.append(altered)
        rng.shuffle(result)
        return result

    if race:
        left = race_examples(events)
        right = race_examples(replace(events))
    else:
        left = receipt_examples(orders, events)
        right = receipt_examples(replace(orders), replace(events))
    compare(left, right, mappings["event"])
    print("Invariant under identifier and order scrambling", source, seed, len(left))


if __name__ == "__main__":
    for seed in SEEDS:
        for source in ("synthetic", "rel-f1"):
            audit(source, seed)
