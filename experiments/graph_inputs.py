"""S07 comparison contract. Never resolve a run by directory order or read test labels."""

import json
import re
from dataclasses import dataclass

from .download import HERE, digest
from .freeze import SEEDS, location, verify_frozen
from .graph_slices import Neighborhoods, TYPES
from .training_data import PARTS, examples, read, targets
from .validation import ranking

WEB = HERE.parent / "apps/web/src"
RUNS = HERE.parent / "artifacts/s07/runs"
GRAPH_RUNS = HERE.parent / "artifacts/s08/runs"
METRICS = ("coverage", "top1", "recall3", "mrr")
JOBS = [(src, seed) for src in TYPES for seed in SEEDS]


def load(path):
    return json.loads(path.read_text())


def checked_id(value):
    if not re.fullmatch(r"\d{8}T\d{6}Z-[a-f0-9]{8}", value):
        raise ValueError("Invalid local run ID")
    return value


def published():
    public = load(WEB / "models.local.json")
    run = checked_id(public["id"])
    report = load(RUNS / run / "metrics-v1.json")
    if report["id"] != run or report["schema"] != "baselines-v1":
        raise ValueError("Missing or mismatched published S07 run")
    from .publish import redact

    if public["records"] != [redact(r) for r in report["records"]]:
        raise ValueError("S07 dashboard differs from recorded metrics")
    return report


def align(saved, observed, answers):
    """Check even the order within each candidate pool. Never append the correct answer."""
    rows = [r for r in observed if r["missing"]]
    expected = [{"event": r["event"], "candidates": r["candidates"]} for r in rows]
    if (
        saved != expected
        or len(rows) != len(answers)
        or {r["event"] for r in rows} != set(answers)
    ):
        raise ValueError("S07 mask, order or candidate set mismatch")
    for item, r in zip(saved, rows, strict=True):
        keys = item["candidates"]
        if len(set(keys)) != len(keys) or len(keys) != len(r["pairs"]):
            raise ValueError("Repeated or unaligned candidate")
    return [
        dict(item, pairs=r["pairs"], baseline=r["baseline"])
        for item, r in zip(saved, rows, strict=True)
    ]


@dataclass
class Cohort:
    source: str
    seed: int
    inputs: dict
    rows: dict
    answers: dict
    control: dict
    context: Neighborhoods


def cohort(report, source, seed, *, replay=False):
    if (source, seed) not in JOBS:
        raise ValueError("Unsupported S08 source or seed")
    manifest = verify_frozen(source, seed, training=True)
    root = location(source, seed)
    fingerprint = digest(root / "manifest.json")
    if report["inputs"][f"{source}-{seed}"] != fingerprint:
        raise ValueError("Frozen cohort changed since S07")
    (record,) = [
        r
        for r in report["records"]
        if (r["task"], r["source"], r["seed"]) == ("ranking", source, seed)
    ]
    if record["state"] != "complete":
        raise ValueError("No verified comparison")
    folder = RUNS / checked_id(report["id"]) / f"ranking-{source}-{seed}"
    for name in ("candidates.json", "model.json"):
        if digest(folder / name) != record["artifacts"][name]:
            raise ValueError("Changed S07 ranking artifact")
    saved = load(folder / "candidates.json")
    if set(saved) != set(PARTS):
        raise ValueError("Only training and validation are permitted")
    rows, answers = {}, {}
    for part, built in zip(PARTS, examples(source, seed), strict=True):
        answers[part], _ = targets(source, seed, part)
        rows[part] = align(saved[part], built, answers[part])
        if (
            len(rows[part]) != manifest["masked"][part]
            or len(rows[part]) != record[part]
            or sum(len(r["candidates"]) for r in rows[part]) != record[part + "_pairs"]
        ):
            raise ValueError("Mask counts differ from S07")
    if set(answers["train"]) & set(answers["validation"]):
        raise ValueError("Repeated target across splits")
    validation = rows["validation"]
    if replay:
        from .graph_tree import predict_pairs

        scores = iter(
            predict_pairs(folder, [v for r in validation for v in r["pairs"]])
        )
        predictions = {
            "baseline": [r["baseline"] for r in validation],
            "xgboost": [[next(scores) for _ in r["candidates"]] for r in validation],
        }
        for method, values in predictions.items():
            if (
                ranking(validation, values, answers["validation"])
                != record["scores"][method]
            ):
                raise ValueError("S07 validation replay failed")
    observed = root / "observed"
    events = [r for part in PARTS for r in read(observed, part)]
    orders = (
        [r for part in PARTS for r in read(observed, part, "orders-")]
        if source == "synthetic"
        else []
    )
    context = Neighborhoods(source, events, orders)
    inputs = dict(
        manifest=fingerprint,
        candidates=record["artifacts"]["candidates.json"],
        model=record["artifacts"]["model.json"],
    )
    return Cohort(source, seed, inputs, rows, answers, record["scores"], context)


def preflight():
    from .leakage import audit

    report = published()
    print("Published S07 run", report["id"], flush=True)
    fingerprints = {}
    for src, seed in JOBS:
        audit(src, seed)
        data = cohort(report, src, seed, replay=True)
        fingerprints[f"{src}-{seed}"] = data.inputs
        count = 0
        for part in PARTS:
            for row in data.rows[part]:
                data.context.build(row)
                count += 1
        print(
            "Exact S07 masks, ordered candidates, scores and graph checks",
            src,
            seed,
            count,
            flush=True,
        )
    return dict(s07=report["id"], inputs=fingerprints)


if __name__ == "__main__":
    preflight()
