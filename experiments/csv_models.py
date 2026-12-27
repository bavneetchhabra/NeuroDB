"""Export only trusted S07 training summaries and non-executable forest arrays."""

import math
import os
from hashlib import sha256
import joblib
import shap
import numpy as np
from .explain import load, pack, WEB
from .publish import RUNS, atomic, digest
from .training_data import examples, read, location
from .runtime import training_table, FIELDS as PLAN
from apps.api.neurodb import csv_models as target
from apps.api.neurodb.drift import reference
from apps.api.neurodb.forest import score, why


def correction(n):
    if n < 3:
        return float(n == 2)
    return 2 * (math.log(n - 1) + np.euler_gamma) - 2 * (n - 1) / n


def export_forest(pipeline, version):
    scaler, model = pipeline.steps[0][1], pipeline.steps[1][1]
    trees = []
    covers = []
    for estimator in model.estimators_:
        t = estimator.tree_
        tree = []

        def visit(i, depth):
            assert i == len(tree)
            a, b = int(t.children_left[i]), int(t.children_right[i])
            if a == -1:
                tree.append(
                    [
                        0,
                        (depth + correction(t.n_node_samples[i]))
                        / len(model.estimators_),
                        -1,
                        -1,
                    ]
                )
            else:
                tree.append([int(t.feature[i]), float(t.threshold[i]), a, b])
                visit(a, depth + 1)
                visit(b, depth + 1)

        visit(0, 0)
        trees.append(tree)
        covers.append(t.weighted_n_node_samples.tolist())
    return dict(
        version=version,
        fields=target.ANOMALY_FIELDS,
        mean=scaler.mean_.tolist(),
        scale=scaler.scale_.tolist(),
        normalizer=correction(model.max_samples_),
        trees=trees,
        covers=covers,
    )


def build():
    os.umask(0o077)
    run = load(WEB / "models.local.json")["id"]
    root = RUNS / run
    if root.resolve().parent != RUNS.resolve():
        raise ValueError("Invalid model location")
    manifest = load(root / "metrics-v1.json")
    if manifest["id"] != run or manifest["inputs"]["synthetic-42"] != digest(
        location("synthetic", 42) / "manifest.json"
    ):
        raise ValueError("Mismatched training inputs")
    records = {
        r["task"]: r
        for r in manifest["records"]
        if r["source"] == "synthetic" and r["seed"] == 42
    }
    for task, fields in dict(
        target.FIELDS, runtime=PLAN + ("capture_rows", "order_rows")
    ).items():
        r = records[task]
        if r["state"] != "complete" or r["fields"] != list(fields):
            raise ValueError("Model schema mismatch")
        for name, checksum in r["artifacts"].items():
            path = root / f"{task}-synthetic-42" / name
            if (
                path.resolve().parent != root.resolve() / f"{task}-synthetic-42"
                or digest(path) != checksum
            ):
                raise ValueError("Artifact mismatch")
    train, valid = examples("synthetic", 42)
    events = read(location("synthetic", 42) / "observed", "train")
    ref = reference(train, events)
    rank = records["ranking"]["artifacts"]["rank.json"]
    if rank != digest(target.LOCAL):
        raise ValueError("Mismatched active ranker")
    version = records["anomaly"]["artifacts"]["forest.joblib"][:16]
    pipeline = joblib.load(root / "anomaly-synthetic-42/forest.joblib")
    forest = export_forest(pipeline, version)
    x = np.asarray([r["values"] for r in train + valid])
    expected = -pipeline.score_samples(x)
    actual = [score(forest, v) for v in x]
    np.testing.assert_allclose(actual, expected, rtol=1e-11, atol=1e-12)
    cut = float(np.quantile(expected[: len(train)], 0.95))
    examples_idx = [0, len(train), int(np.argmax(expected)), len(x) - 1]
    native = shap.TreeExplainer(pipeline[-1]).shap_values(
        pipeline[:-1].transform(x[examples_idx])
    )
    for idx, truth in zip(examples_idx, native, strict=True):
        result = why(forest, x[idx].tolist())
        np.testing.assert_allclose(result["effects"], truth, atol=1e-8)
        np.testing.assert_allclose(result["anomaly"], expected[idx], atol=1e-10)
    timing = training_table()
    if timing != load(root / "runtime-synthetic-42/runtime-table.json"):
        raise ValueError("Runtime data changed")
    sizes = [r["values"][-2:] for r in timing if r["split"] == "train"]
    runtime = dict(
        version=records["runtime"]["artifacts"]["model.json"][:16],
        fields=records["runtime"]["fields"],
        ranges=[[min(v), max(v)] for v in zip(*sizes)],
    )
    forest["threshold"] = cut
    raw = pack(forest)
    # Keep replication checkpoints visible without selecting the best seed on the upload.
    offline = []
    for record in manifest["records"]:
        if record["state"] != "complete" or (
            record["source"] == "synthetic"
            and record["seed"] == 42
            and record["task"] in ("ranking", "anomaly", "runtime")
        ):
            continue
        task = record["task"]
        source = record["source"]
        name = "forest.joblib" if task in ("amount", "anomaly") else "model.json"
        offline.append(
            dict(
                source=source,
                task=task,
                seed=record["seed"],
                fields=record["fields"],
                version=record["artifacts"][name][:16],
            )
        )
    graph_path = WEB / "graph.local.json"
    graph = load(graph_path) if graph_path.exists() else {}
    graph_id = graph.get("id") if graph.get("s07") == run else None
    meta = dict(
        run=run,
        format=target.FORMAT,
        code=target.fingerprint(),
        preprocessing=target.PREPROCESS,
        reference=ref,
        reference_sha256=target.reference_hash(ref),
        offline=offline,
        graph_run=graph_id,
        models=dict(
            ranking=dict(version=rank[:16], sha256=rank, fields=target.PAIR_FIELDS),
            anomaly=dict(
                version=version,
                sha256=sha256(raw).hexdigest(),
                fields=target.ANOMALY_FIELDS,
                threshold=cut,
            ),
            runtime=runtime,
        ),
    )
    atomic(target.FOREST, raw)
    atomic(target.REFERENCE, pack(meta))
    print(
        "Verified portable forest",
        len(x),
        "scores, max error",
        float(max(abs(expected - actual))),
        "and",
        len(native),
        "TreeExplainer vectors",
    )
    print(
        "Reference",
        run,
        len(train),
        "payments",
        ref["features"]["pair.log_paise"]["n"],
        "pairs. Train-only threshold",
        cut,
    )
    print("Training counts", runtime["ranges"])


if __name__ == "__main__":
    build()
