"""Observed-only transforms. No path to the evaluator's labels or clean tables."""

from collections import Counter
from random import Random


def scramble(rows, seed, keys):
    """Opaque per-column node identifiers, independent of order and input numbering."""
    rng = Random(seed)
    maps = {}
    for key in keys:
        values = sorted({row[key] for row in rows if row[key]})
        maps[key] = {v: f"{rng.getrandbits(96):024x}" for v in values}
    output = [
        {k: maps[k][v] if k in maps and v else v for k, v in row.items()}
        for row in rows
    ]
    rng.shuffle(output)
    return output


def history(rows, cutoff):
    """Return both directions of visible edges strictly before the prediction day."""
    edges = set()
    for row in rows:
        if row["day"] < cutoff and row["link"]:
            a = ("event", row["event"])
            b = ("target", row["link"])
            edges.update(((a, b), (b, a)))
    return edges


def amount_inputs(rows):
    # Deliberately exclude IDs, row positions, purchase dates and missingness indicators.
    return Counter(int(row["amount"]) for row in rows)


def eligible(source, task):
    return source in {
        "shared_amount": ("olist", "synthetic"),
        "receipt_link": ("synthetic",),
        "historical_constructor": ("rel-f1",),
        "sql": ("synthetic", "olist", "rel-f1"),
    }.get(task, ())
