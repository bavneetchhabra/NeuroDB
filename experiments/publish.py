"""Publish aggregate validation results only after checking run, inputs and artifacts."""

import argparse
import json
import os
import re
from math import isfinite
from pathlib import Path
from uuid import uuid4

from apps.api.neurodb.ranking import parse_trees
from .download import BASE, HERE, digest
from .freeze import SEEDS, location, verify_frozen
from .runtime import training_table
from . import real_runtime

RUNS = BASE.parent / "s07/runs"
METRICS = {
    "amount": (("rules", "forest"), ("precision", "recall", "average_precision")),
    "anomaly": (("rules", "forest"), ("precision", "recall", "average_precision")),
    "ranking": (("baseline", "xgboost"), ("coverage", "top1", "recall3", "mrr")),
    "runtime": (("median", "cost", "xgboost"), ("mae_ms", "q_error")),
}
TASKS = (
    ("amount", "olist"),
    ("amount", "synthetic"),
    ("anomaly", "synthetic"),
    ("ranking", "synthetic"),
    ("ranking", "rel-f1"),
)
CARDS = {
    "amount": "Tenfold amount stress. Only the observed log amount enters the model. Compare with the training upper whisker at the same 5% review budget. Native currency is retained. High legitimate payments can also be flagged.",
    "anomaly": "Observed receipts in chronological order. Rules check missing links, reference reuse, amount, merchant and time. Isolation Forest uses training-only standardization. Score at a 5% review budget. Ordinary large payments and plausible swaps remain difficult.",
    "ranking": "All observed candidates are retained. Missing targets count as zero. Ties receive expected credit across possible orders. No IDs, answer columns or future participation enter the feature matrix. Scores are advisory.",
    "runtime": "Measured warm PostgreSQL client medians only. One machine. All seeds and index layouts sharing parameters stay together. The extra template and wide windows remain reserved. Features use plain estimates and fixed table sizes.",
}


def number(value):
    if type(value) not in (int, float) or not isfinite(value) or value < 0:
        raise ValueError("Invalid metric")
    return value


def redact(r):
    task, source, seed = r["task"], r["source"], r["seed"]
    if (
        task == "runtime"
        and (source not in ("synthetic", *real_runtime.REAL) or seed != 42)
    ) or (task != "runtime" and ((task, source) not in TASKS or seed not in SEEDS)):
        raise ValueError("Unknown model or source")
    out = dict(task=task, source=source, seed=seed, state=r["state"])
    if r["state"] == "pending":
        return out
    if r["state"] != "complete":
        raise ValueError("Unverified run")
    for key in ("train", "validation", "steps", "seconds"):
        out[key] = number(r[key])
    if min(out["train"], out["validation"], out["steps"]) <= 0:
        raise ValueError("Empty run")
    for key in (
        "train_groups",
        "validation_groups",
        "positives",
        "train_pairs",
        "validation_pairs",
    ):
        if key in r:
            out[key] = number(r[key])
    models, metrics = METRICS[task]
    out["scores"] = {m: {k: number(r["scores"][m][k]) for k in metrics} for m in models}
    if task != "runtime" and any(
        v > 1 for s in out["scores"].values() for v in s.values()
    ):
        raise ValueError("Metric exceeds unit range")
    if "history" in r:
        if len(r["history"]) != r["steps"]:
            raise ValueError("Incomplete training curve")
        out["history"] = [number(v) for v in r["history"]]
    return out


def atomic(path, payload):
    tmp = path.with_name("." + uuid4().hex + ".tmp")
    tmp.write_bytes(payload)
    os.replace(tmp, path)


def card(row, public, run_id):
    task = row["task"]
    fields = ", ".join(row.get("fields", []))
    lines = [
        f"# {row['source']} · {task}",
        "",
        f"Run {run_id} · seed {row['seed']} · {row['state']}",
        "",
        CARDS[task],
        "",
    ]
    if row["state"] == "pending":
        lines.append(row["reason"])
    else:
        lines.extend(
            [
                f"Training size {row['train']}. Validation size {row['validation']}. Test metrics are sealed.",
                "",
                f"Inputs include {fields}.",
                "",
                "## Validation",
                "",
                "| Method | Metric | Value |",
                "|---|---|---:|",
            ]
        )
        for name, metrics in public["scores"].items():
            lines.extend(f"| {name} | {k} | {v:.6g} |" for k, v in metrics.items())
        lines.extend(
            [
                "",
                "## Fit settings",
                "",
                "```json",
                json.dumps(row["parameters"], indent=2),
                "```",
            ]
        )
    return "\n".join(lines) + "\n"


def publish(root):
    report = json.loads((root / "metrics-v1.json").read_text())
    if (
        report["schema"] != "baselines-v1"
        or report["id"] != root.name
        or not re.fullmatch(r"\d{8}T\d{6}Z-[a-f0-9]{8}", root.name)
    ):
        raise ValueError("Unexpected run identity")
    for seed in SEEDS:
        for src in ("olist", "synthetic", "rel-f1"):
            verify_frozen(src, seed)
            if (
                digest(location(src, seed) / "manifest.json")
                != report["inputs"][f"{src}-{seed}"]
            ):
                raise ValueError("Cohort changed after training")
    from .salt import check_run

    check_run(report)
    pending = {(task, src, seed) for task, src in TASKS for seed in SEEDS} | {
        ("runtime", "synthetic", 42)
    }
    if any(
        row["task"] == "runtime" and row["source"] in real_runtime.REAL
        for row in report["records"]
    ):
        pending.update(("runtime", src, 42) for src in real_runtime.PUBLIC)
        if any(row["source"] == "salt" for row in report["records"]):
            pending.add(("runtime", "salt", 42))
    records = []
    bundle = None
    for row in report["records"]:
        public = redact(row)
        records.append(public)
        task, src, seed = row["task"], row["source"], row["seed"]
        pending.remove((task, src, seed))
        folder = root / f"{task}-{src}-{seed}"
        if row["state"] == "complete":
            expected = {
                "ranking": "model.json",
                "runtime": "model.json",
                "amount": "forest.joblib",
                "anomaly": "forest.joblib",
            }[task]
            if expected not in row["artifacts"]:
                raise ValueError("Missing trained model")
            for name, checksum in row["artifacts"].items():
                if Path(name).name != name or digest(folder / name) != checksum:
                    raise ValueError("Artifact changed after training")
            if task == "runtime" and json.loads(
                (folder / "runtime-table.json").read_text()
            ) != (
                training_table()
                if src == "synthetic"
                else real_runtime.training_table(src)
            ):
                raise ValueError("Timing labels changed")
            if (task, src, seed) == ("ranking", "synthetic", 42):
                bundle = (folder / "rank.json").read_bytes()
                parse_trees(bundle)
        (folder / "MODEL_CARD.md").write_text(card(row, public, root.name))
    if pending:
        raise ValueError("Incomplete experiment set")
    aggregate = dict(schema=report["schema"], id=report["id"], records=records)
    atomic(
        HERE.parent / "apps/web/src/models.local.json",
        json.dumps(aggregate, allow_nan=False).encode(),
    )
    atomic(HERE.parent / "apps/api/neurodb/rank.local.json", bundle or b"{}")
    print("Published", len(records), "validation records from", root.name)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", help="Optional local run ID")
    args = parser.parse_args()
    root = (
        RUNS / args.run
        if args.run
        else sorted(RUNS.glob("*/metrics-v1.json"))[-1].parent
    )
    if root.resolve().parent != RUNS.resolve():
        raise ValueError("Expected a local run")
    publish(root)
