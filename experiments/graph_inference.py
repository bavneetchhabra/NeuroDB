"""Offline selected rankers. Prediction accepts observed data only, never answers."""

import random
import json
import sys
import subprocess
from collections import defaultdict

import numpy as np
import torch

from .download import digest
from .graph_inputs import GRAPH_RUNS, JOBS, checked_id, cohort, load, published
from .graph_model import BATCH, LinkSAGE, initialize, pack, predict
from .graph_report import PUBLIC, selection
from .graph_slices import Neighborhoods
from .validation import ranking


def graph_scores(path, source, context, rows):
    record = load(path / "result.json")
    if digest(path / "weights.pt") != record["artifacts"]["weights.pt"]:
        raise ValueError("Checkpoint changed")
    model = LinkSAGE(source)
    model.load_state_dict(
        torch.load(path / "weights.pt", weights_only=True, map_location="cpu")
    )
    batches = [
        pack(source, [(context.build(r), r["pairs"]) for r in rows[i : i + BATCH]])
        for i in range(0, len(rows), BATCH)
    ]
    return predict(model, batches)


def score_default(root, source, seed, context, rows):
    """Apply the frozen per-task decision without changing or truncating candidates."""
    if (source, seed) not in JOBS or source != context.source:
        raise ValueError("Unknown candidate source")
    protocol = load(root / "selection.json")
    if (
        protocol != selection(load(root / "metrics-v1.json"))
        or protocol["id"] != root.name
    ):
        raise ValueError("Unverified default")
    method = protocol["selection"][source]["default"]
    if method == "graph":
        return graph_scores(root / f"{source}-{seed}", source, context, rows)
    if method == "baseline":
        return [r["baseline"] for r in rows]
    if method != "xgboost":
        raise ValueError("Unknown ranker")
    pairs = [pair for r in rows for pair in r["pairs"]]
    if not pairs:
        return [[] for _ in rows]
    checksum = load(root / "preflight.json")["inputs"][f"{source}-{seed}"]["model"]
    output = subprocess.run(
        [
            sys.executable,
            "-m",
            "experiments.graph_tree",
            protocol["s07"],
            source,
            str(seed),
            checksum,
        ],
        input=json.dumps(pairs, allow_nan=False),
        stdout=subprocess.PIPE,
        check=True,
        text=True,
    )
    values = iter(json.loads(output.stdout))
    return [[next(values) for _ in r["candidates"]] for r in rows]


def remap(context, rows, seed):
    rng = random.Random(seed + 9203)
    keys = defaultdict(dict)

    def convert(field, x):
        return keys[field].setdefault(x, str(rng.getrandbits(128))) if x else x

    def changed(records):
        out = []
        for record in records:
            copy = dict(record)
            for field in (
                "event",
                "customer",
                "merchant",
                "driver",
                "link",
                "race",
                "reference",
            ):
                if field in copy:
                    copy[field] = convert(field, copy[field])
            out.append(copy)
        rng.shuffle(out)
        return out

    events = changed(context.events.values())
    orders = changed(getattr(context, "orders", {}).values())
    transformed = [
        dict(
            r,
            event=convert("event", r["event"]),
            candidates=[convert("link", k) for k in r["candidates"]],
        )
        for r in rows
    ]
    return Neighborhoods(context.source, events, orders), transformed


def audit_inference():
    report = load(PUBLIC)
    root = GRAPH_RUNS / checked_id(report["id"])
    baseline = published()
    if report["s07"] != baseline["id"]:
        raise ValueError("Stale graph selection")
    for src, seed in JOBS:
        initialize(seed)
        data = cohort(baseline, src, seed)
        rows = data.rows["validation"]
        folder = root / f"{src}-{seed}"
        result = load(folder / "result.json")
        expected = load(folder / "validation-logits.json")[result["best_epoch"] - 1]
        if graph_scores(folder, src, data.context, rows) != expected:
            raise ValueError("Checkpoint does not reproduce validation logits")
        altered = graph_scores(folder, src, *remap(data.context, rows, seed))
        for a, b in zip(expected, altered, strict=True):
            np.testing.assert_allclose(a, b, atol=1e-5, rtol=1e-5)
        method = report["selection"][src]["default"]
        values = score_default(root, src, seed, data.context, rows)
        goal = result["graph"] if method == "graph" else data.control[method]
        if ranking(rows, values, data.answers["validation"]) != goal:
            raise ValueError("Selected ranker scores changed")
        print(
            "Replayed selected ranker and scrambled graph identifiers",
            src,
            seed,
            method,
            len(rows),
            flush=True,
        )


if __name__ == "__main__":
    audit_inference()
