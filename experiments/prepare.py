"""Offline source checks and seeded FK masking. No model fitting or serving."""

import argparse
import csv
import json
import os
import random
import tempfile
from collections import Counter
from datetime import datetime
from decimal import Decimal
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

from .download import SOURCES, raw, verify


def olist(folder):
    with ZipFile(folder / "olist.zip") as archive:

        def rows(name, columns):
            with archive.open("olist_" + name + "_dataset.csv") as file:
                reader = csv.DictReader(TextIOWrapper(file, encoding="utf-8-sig"))
                if not set(columns) <= set(reader.fieldnames or []):
                    raise ValueError("Unexpected columns in " + name)
                for row in reader:
                    yield tuple(row[k].strip() for k in columns)

        orders = {}
        for key, stamp in rows("orders", ["order_id", "order_purchase_timestamp"]):
            if not key or key in orders:
                raise ValueError("Order key missing or duplicated")
            orders[key] = datetime.fromisoformat(stamp).isoformat()
        keys = set()
        counts = Counter()
        payments = []
        zero = 0
        for order, seq, amount, method in rows(
            "order_payments",
            ["order_id", "payment_sequential", "payment_value", "payment_type"],
        ):
            pk = (order, int(seq))
            if pk in keys or order not in orders or int(seq) < 1 or not method:
                raise ValueError("Duplicate payment or missing order")
            keys.add(pk)
            cents = Decimal(amount) * 100
            if not cents.is_finite() or cents != int(cents) or cents < 0:
                raise ValueError("Invalid BRL amount")
            if not cents:
                zero += 1
                continue
            counts[order] += 1
            payments.append((orders[order], order, order, int(cents), method))
    return payments, dict(
        orders=len(orders),
        payments=len(keys),
        excluded_zero=zero,
        multiple_payments=sum(v > 1 for v in counts.values()),
        orders_without_positive_payment=len(orders) - len(counts),
    )


def racing(folder):
    import pyarrow.parquet as pq

    def table(name, *columns):
        return pq.read_table(
            folder / (name + ".parquet"), columns=list(columns)
        ).to_pylist()

    def keys(name, pk, *fields):
        rows = table(name, pk, *fields)
        result = {r[pk]: r for r in rows}
        if None in result or len(result) != len(rows):
            raise ValueError("Missing or duplicate " + pk)
        return result

    races = keys("races", "raceId", "date")
    drivers = keys("drivers", "driverId")
    teams = keys("constructors", "constructorId")
    results = keys("results", "resultId", "raceId", "driverId", "constructorId", "date")
    records = []
    for item in results.values():
        race, driver, team = item["raceId"], item["driverId"], item["constructorId"]
        if (
            race not in races
            or driver not in drivers
            or team not in teams
            or item["date"] is None
            or item["date"] != races[race]["date"]
        ):
            raise ValueError("Broken race membership")
        records.append((item["date"].isoformat(), race, team, driver, None))
    return records, dict(
        races=len(races),
        drivers=len(drivers),
        constructors=len(teams),
        results=len(results),
    )


def split(records, source):
    times = sorted(r[0] for r in records)
    if source == "rel-f1":
        val, test = "2005-01-01", "2010-01-01"
    else:
        val, test = times[len(times) * 6 // 10], times[len(times) * 8 // 10]
    parts = {name: [] for name in ("train", "validation", "test")}
    membership = {}
    for row in records:
        stamp, group = row[:2]
        part = "train" if stamp < val else "validation" if stamp < test else "test"
        if membership.setdefault(group, part) != part:
            raise ValueError("Group crosses temporal boundary")
        parts[part].append(row)
    if any(not v for v in parts.values()):
        raise ValueError("Insufficient dates for chronological evaluation")
    return parts


def prepare(source, seed, *, replay_root=None):
    config = SOURCES[source]
    if config.get("gated"):
        raise ValueError("SALT requires a separately authorized import")
    folder = raw(source)
    for name, checksum in config["files"].items():
        verify(folder / name, checksum)
    records, summary = (olist if source == "olist" else racing)(folder)
    partitions = split(records, source)
    dest = (replay_root or folder.parent) / ("prepared-v1-" + str(seed))
    if dest.exists():
        raise FileExistsError("Preserving existing experiment " + str(dest))
    profile = dict(
        source=source,
        version=config["version"],
        seed=seed,
        counts=summary,
        splits={},
        masked={},
    )
    rng = random.Random(seed)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        root = Path(tmp)
        for name, rows in partitions.items():
            groups = sorted({row[1] for row in rows})
            masked = set(rng.sample(groups, max(1, len(groups) // 20)))
            rng.shuffle(rows)
            profile["splits"][name] = len(rows)
            profile["masked"][name] = sum(r[1] in masked for r in rows)
            for layer in ("clean", "observed", "private_truth"):
                (root / layer).mkdir(exist_ok=True)
                with (root / layer / (name + ".csv")).open("x", newline="") as f:
                    writer = csv.writer(f)
                    columns = (
                        ["row_id", "purchase_day", "brl_cents", "method", "order_id"]
                        if source == "olist"
                        else [
                            "row_id",
                            "race_day",
                            "race_id",
                            "driver_id",
                            "constructor_id",
                        ]
                    )
                    writer.writerow(
                        ["row_id", columns[-1]] if layer == "private_truth" else columns
                    )
                    for i, (date, group, target, feature, method) in enumerate(rows):
                        key = name + "-" + str(i)
                        if layer == "private_truth":
                            if group in masked:
                                writer.writerow([key, target])
                            continue
                        values = (
                            [feature, method] if source == "olist" else [group, feature]
                        )
                        writer.writerow(
                            [
                                key,
                                date[:10],
                                *values,
                                (
                                    None
                                    if layer == "observed" and group in masked
                                    else target
                                ),
                            ]
                        )
            # A group can never leave one of its sibling links visible.
        (root / "profile.json").write_text(json.dumps(profile, indent=2) + "\n")
        os.rename(root, dest)
    return profile


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=["olist", "rel-f1"])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.seed), indent=2))
