"""Offline blind cases and an additional temporal, merchant-disjoint stress split."""

import csv
import json
import os
import tempfile
from pathlib import Path
from random import Random

from apps.api.neurodb.synthetic import CITIES
from .cohorts import write
from .dashboard import SPLITS
from .download import BASE
from .freeze import SEEDS, files, location, verify_frozen

KINDS = (
    "irrelevant_large",
    "two_pairs",
    "collision",
    "retry",
    "no_effect",
    "impossible",
    "ordinary",
    "ordinary",
    "ordinary",
    "ordinary",
)


def blind_case(seed, kind):
    rng = Random(seed)

    def key():
        return f"{rng.getrandbits(96):024x}"

    city, other, third = rng.sample(CITIES, 3)
    orders = []
    captures = []
    answers = {}
    case = key()

    def add(cities, amount, number=1, known=False, late=False):
        merchant = key()
        minute = rng.randrange(1320)
        pool = []
        for place in cities:
            order = key()
            orders.append(
                dict(
                    order_id=order,
                    city=place,
                    merchant=merchant,
                    minute=minute,
                    amount=amount,
                )
            )
            pool.append(order)
        for link in rng.sample(pool, number):
            payment = key()
            captures.append(
                dict(
                    payment_id=payment,
                    merchant=merchant,
                    reference=key(),
                    amount=amount,
                    minute=minute + (45 if late else rng.randrange(31)),
                    observed_order_id=link if known else None,
                )
            )
            answers[payment] = link

    base = rng.randrange(5, 31) * 1000
    if kind == "irrelevant_large":
        add([city, city], base * 4)
        add([city, other], base)
    elif kind == "two_pairs":
        add([city, other], base)
        add([third, city], base * 2)
    elif kind == "collision":
        add([city, other, third], base, 2)
    elif kind == "retry":
        add([city], base, known=True)
        captures.append(dict(captures[-1], payment_id=key()))
        answers[captures[-1]["payment_id"]] = None
    elif kind == "no_effect":
        add([other, third], base)
    elif kind == "impossible":
        add([city], base, late=True)
    else:
        for _ in range(rng.randint(1, 4)):
            add(rng.choices(CITIES, k=rng.randint(1, 3)), rng.randint(10, 999) * 100)
    for _ in range(rng.randrange(1, 5)):
        add([rng.choice(CITIES)], rng.randrange(1, 300) * 100, known=True)
    rng.shuffle(orders)
    rng.shuffle(captures)
    return dict(case=case, city=city, orders=orders, captures=captures), dict(
        case=case, seed=seed, kind=kind, answers=answers
    )


def freeze_controls(root):
    visible = []
    private = []
    for group in range(12):
        for index, kind in enumerate(KINDS):
            data, truth = blind_case(910000 + group * 100 + index, kind)
            visible.append(data)
            private.append(truth)
    Random(901).shuffle(visible)
    for layer, records in [("observed", visible), ("private_truth", private)]:
        (root / layer).mkdir()
        with (root / layer / "cases.jsonl").open("x") as f:
            for record in records:
                print(json.dumps(record), file=f)
    counts = {}
    for seed in SEEDS:
        verify_frozen("synthetic", seed)
        folder = location("synthetic", seed) / "observed"
        train_merchants = set()
        for part in SPLITS:
            for prefix in ("orders-", ""):
                name = prefix + part + ".csv"
                with (folder / name).open(newline="") as f:
                    rows = [
                        r
                        for r in csv.DictReader(f)
                        if (r["merchant"] in ("M19", "M20")) == (part == "test")
                    ]
                merchants = {r["merchant"] for r in rows}
                if part == "test" and train_merchants & merchants:
                    raise ValueError("Unseen merchant leakage")
                if part != "test":
                    train_merchants.update(merchants)
                write(root / "observed" / str(seed) / name, rows)
                counts[f"{seed}/{name}"] = len(rows)
    manifest = dict(
        protocol="controls-v2", cases=len(visible), counts=counts, files=files(root)
    )
    (root / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n"
    )
    return manifest


if __name__ == "__main__":
    os.umask(0o077)
    target = BASE / "synthetic/controls-v2"
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        root = Path(tmp) / "controls"
        root.mkdir()
        result = freeze_controls(root)
        if target.exists():
            if files(root) != files(target):
                raise ValueError("Changed control set")
        else:
            root.rename(target)
        print(result["cases"], "blind cases and merchant-disjoint splits for", SEEDS)
