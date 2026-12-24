"""Observed-only prediction workers for S09. No training or downstream selection."""

import csv
import json
from math import log1p
from statistics import median, quantiles
from time import perf_counter

from . import blind, runtime, real_runtime
from .download import digest
from .features import race_examples, receipt_examples
from .freeze import SEEDS, location
from .graph_inputs import GRAPH_RUNS, JOBS, RUNS, checked_id, load
from .graph_slices import Neighborhoods
from .publish import atomic

PARTS = ("train", "validation", "test")


def save(path, data):
    atomic(path, (json.dumps(data, allow_nan=False, sort_keys=True) + "\n").encode())


def csv_rows(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def observed(source, seed, prefix):
    root = location(source, seed) / "observed"
    events = []
    orders = []
    last = None
    for part in PARTS:
        batch = csv_rows(root / f"{prefix}{part}.csv")
        if last and min(r["day"] for r in batch) <= last:
            raise ValueError("Overlapping evaluation days")
        last = max(r["day"] for r in batch)
        events.extend(batch)
        if source == "synthetic":
            orders.extend(csv_rows(root / f"orders-{part}.csv"))
    ctx = Neighborhoods(source, events, orders)
    current = {r["event"] for r in batch}
    examples = (
        race_examples(events)
        if source == "rel-f1"
        else receipt_examples(orders, events)
    )
    return ctx, [r for r in examples if r["event"] in current]


def amounts(source, seed):
    root = location(source, seed) / "shared_observed"
    lo, _, hi = quantiles(
        [log1p(int(r["amount"])) for r in csv_rows(root / "train.csv")]
    )
    rows = []
    for r in csv_rows(root / "test.csv"):
        if set(r) != {"event", "amount"}:
            raise ValueError("Unexpected feature")
        x = log1p(int(r["amount"]))
        rows.append(
            dict(event=r["event"], values=[x], rule=int(x > hi + 1.5 * (hi - lo)))
        )
    return rows


def reserved(source, seed, training):
    synthetic = source == "synthetic"
    root = runtime.ROOT if synthetic else real_runtime.ROOT / source
    grid = runtime.grid() if synthetic else real_runtime.grid(source)
    _, info = (
        runtime.inputs(seed) if synthetic else real_runtime.source_info(source, seed)
    )
    for key, (split, template, *_) in grid.items():
        if split != "reserved":
            continue
        file = root / str(seed) / (key + ".json")
        record = load(file)
        if synthetic:
            runtime.check(record, seed, key, info)
        else:
            real_runtime.check(record, source, seed, key, info)
        if any(record[k] != v for k, v in training[0]["environment"].items()) or any(
            key == r["group"] for r in training
        ):
            raise ValueError("Incompatible lab environment or repeated group")
        for side in "ab":
            plan = record["plans"][side]
            if synthetic:
                x = runtime.pre_execution(plan, record["counts"])
            else:
                stats = real_runtime.features(plan["estimate"])
                x = [stats[k] for k in real_runtime.FIELDS] + [info["rows"]]
            yield dict(
                group=key,
                template=template,
                seed=seed,
                values=x,
                evidence=digest(file),
                median_ms=record["reads"][side]["median_ms"],
                variant=record["variant"] if side == "b" else "baseline",
                gain_pct=record["gain_pct"],
                write_loss_pct=record["write_loss_pct"],
                index_bytes=record["index_bytes"],
            )


def runtime_predictions(folder, source, seed):
    import numpy as np
    from xgboost import XGBRegressor

    table = load(folder / "runtime-table.json")
    constants = load(folder / "baselines.json")
    fallback = median(r["median_ms"] for r in table if r["split"] == "train")
    rows = list(reserved(source, seed, table))
    model = XGBRegressor(n_jobs=1)
    model.load_model(folder / "model.json")
    pred = (
        np.expm1(model.predict(np.asarray([r["values"] for r in rows])))
        .clip(min=0)
        .tolist()
    )
    for row, p in zip(rows, pred, strict=True):
        row["unseen_template"] = row["template"] not in constants["medians"]
        row["predictions"] = dict(
            median=constants["medians"].get(row["template"], fallback),
            cost=max(0, constants["slope"] * row["values"][0] + constants["intercept"]),
            xgboost=p,
        )
    return rows


def detect(folder, rows):
    import joblib

    model = joblib.load(folder / "forest.joblib")
    return dict(
        events=[r["event"] for r in rows],
        amounts=[r["values"][0] for r in rows],
        scores=dict(
            rules=[r["rule"] for r in rows],
            forest=(-model.score_samples([r["values"] for r in rows])).tolist(),
        ),
    )


def predict(root, protocol):
    """Classical worker, isolated from the native PyTorch runtime."""
    from .graph_tree import predict_pairs

    s07 = RUNS / checked_id(protocol["s07"])
    records = load(s07 / "metrics-v1.json")["records"]

    def folder(task, source, seed):
        (record,) = [
            r
            for r in records
            if (r["task"], r["source"], r["seed"]) == (task, source, seed)
        ]
        path = s07 / f"{task}-{source}-{seed}"
        if record["state"] != "complete" or any(
            digest(path / name) != sha for name, sha in record["artifacts"].items()
        ):
            raise ValueError("Missing or changed baseline")
        return path

    outputs = []
    for src, seed in JOBS:
        path = folder("ranking", src, seed)
        for prefix in (["", "stress-1-", "stress-15-"] if src == "synthetic" else [""]):
            start = perf_counter()
            _, batch = observed(src, seed, prefix)
            rows = [r for r in batch if r["missing"]]
            pairs = [x for r in rows for x in r["pairs"]]
            values = iter(predict_pairs(path, pairs) if pairs else [])
            outputs.append(
                dict(
                    task="ranking",
                    source=src,
                    seed=seed,
                    prefix=prefix,
                    pool=[
                        dict(event=r["event"], candidates=r["candidates"]) for r in rows
                    ],
                    scores=dict(
                        baseline=[r["baseline"] for r in rows],
                        xgboost=[[next(values) for _ in r["candidates"]] for r in rows],
                    ),
                    seconds=perf_counter() - start,
                )
            )
            if src == "synthetic" and not prefix:
                start = perf_counter()
                outputs.append(
                    dict(
                        task="anomaly",
                        source=src,
                        seed=seed,
                        **detect(folder("anomaly", src, seed), batch),
                        seconds=perf_counter() - start,
                    )
                )
    for seed in SEEDS:
        for src in ("synthetic", "olist"):
            start = perf_counter()
            outputs.append(
                dict(
                    task="amount",
                    source=src,
                    seed=seed,
                    **detect(folder("amount", src, seed), amounts(src, seed)),
                    seconds=perf_counter() - start,
                )
            )
        for src in ("synthetic", "olist", "rel-f1", "salt"):
            if not any(
                r["task"] == "runtime"
                and r["source"] == src
                and r["state"] == "complete"
                for r in records
            ):
                continue
            start = perf_counter()
            outputs.append(
                dict(
                    task="runtime",
                    source=src,
                    seed=seed,
                    rows=runtime_predictions(folder("runtime", src, 42), src, seed),
                    seconds=perf_counter() - start,
                )
            )
    save(root / "classical.json", outputs)


def deep(root, protocol):
    from .graph_inference import graph_scores, score_default
    from .graph_model import initialize

    path = GRAPH_RUNS / checked_id(protocol["id"])
    outputs = load(root / "classical.json")
    for job in outputs:
        if job["task"] != "ranking":
            continue
        src, seed = job["source"], job["seed"]
        initialize(seed)
        start = perf_counter()
        context, batch = observed(src, seed, job["prefix"])
        rows = [r for r in batch if r["missing"]]
        if job["pool"] != [
            dict(event=r["event"], candidates=r["candidates"]) for r in rows
        ]:
            raise ValueError("Different candidate order")
        job["scores"]["graph"] = graph_scores(
            path / f"{src}-{seed}", src, context, rows
        )
        job["seconds"] += perf_counter() - start
    save(root / "predictions.json", outputs)
    initialize(42)

    def score(context, rows):
        return score_default(path, "synthetic", 42, context, rows)

    result = {}
    for data in load(root / "observed.json"):
        start = perf_counter()
        scores = blind.observed_scores(data, score)
        result[data["case"]] = dict(
            ranks=scores, rank_ms=(perf_counter() - start) * 1000
        )
    save(root / "receipt-scores.json", result)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    run = Path(sys.argv[2])
    {"classic": predict, "graph": deep}[sys.argv[1]](run, load(run / "selection.json"))
