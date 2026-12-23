"""Describe training distributions without using held-out labels to select features."""

import argparse
import json
from collections import Counter
from statistics import median

from .dashboard import audit, read
from .download import raw


def explore(source, seed):
    profile = audit(source, seed)
    folder = raw(source).parent / ("prepared-v1-" + str(seed))
    rows = read(folder / "observed/train.csv")
    dates = [r[1] for r in rows]
    report = dict(
        source=source,
        seed=seed,
        train_rows=len(rows),
        first_day=min(dates),
        last_day=max(dates),
        missing_target=profile["masked"]["train"],
    )
    if source == "olist":
        amounts = [int(r[2]) for r in rows]
        report.update(
            brl_centavos=dict(
                min=min(amounts), median=median(amounts), max=max(amounts)
            ),
            method_counts=dict(Counter(r[3] for r in rows)),
        )
    else:
        sizes = list(Counter(r[2] for r in rows).values())
        report.update(
            races=len(sizes),
            distinct_drivers=len({r[3] for r in rows}),
            results_per_race=dict(min=min(sizes), median=median(sizes), max=max(sizes)),
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(
        json.dumps(
            [explore(source, args.seed) for source in ("olist", "rel-f1")], indent=2
        )
    )
