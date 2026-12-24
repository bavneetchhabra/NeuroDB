"""Validate private graph evidence, freeze the validation choice and export only aggregates."""

import argparse
import json
import math
import os
from statistics import mean, median

from .download import digest
from .graph_inputs import (
    GRAPH_RUNS,
    JOBS,
    METRICS,
    WEB,
    checked_id,
    cohort,
    load,
    published,
)
from .graph_slices import TYPES
from .publish import atomic
from .validation import ranking

VERSION = "graph-v1"
MODELS = ("baseline", "xgboost", "graph")
PUBLIC = WEB / "graph.local.json"


def number(x, maximum=math.inf):
    if type(x) not in (float, int) or not math.isfinite(x) or not 0 <= x <= maximum:
        raise ValueError("Invalid graph measurement")
    return x


def scores(stats):
    return {k: number(stats[k], 1) for k in METRICS}


def select(records):
    """Equal seed weights. Exact ties prefer the simpler incumbent."""
    if [(r["source"], r["seed"]) for r in records] != JOBS:
        raise ValueError("Incomplete graph comparison")
    choices = {}
    for source in TYPES:
        subset = [r for r in records if r["source"] == source]
        means = {
            m: {k: mean(r["scores"][m][k] for r in subset) for k in METRICS}
            for m in MODELS
        }
        winner = max(MODELS, key=lambda m: means[m]["mrr"])
        choices[source] = dict(default=winner, means=means)
    return choices


def verify_fit(path, data):
    result = load(path / "result.json")
    if (result["source"], result["seed"], result["inputs"], result["controls"]) != (
        data.source,
        data.seed,
        data.inputs,
        data.control,
    ):
        raise ValueError("Mismatched graph fit")
    for name in (
        "weights.pt",
        "epochs.json",
        "inference-ms.json",
        "validation-logits.json",
    ):
        if digest(path / name) != result["artifacts"][name]:
            raise ValueError("Graph evidence changed")
    observed = data.rows["train"]
    covered = sum(
        data.answers["train"][r["event"]] in r["candidates"] for r in observed
    )
    if (len(observed), covered, len(data.rows["validation"])) != (
        result["train"],
        result["supervised"],
        result["validation"],
    ):
        raise ValueError("Graph split size mismatch")
    check = result["check"]
    if (
        check["queries"] != 4
        or check["hits"] != 4
        or check["final"] >= check["initial"] / 2
    ):
        raise ValueError("Failed tiny training diagnostic")
    history = load(path / "epochs.json")
    logits = load(path / "validation-logits.json")
    if len(history) != result["epochs"] or not 1 <= len(history) <= 20:
        raise ValueError("Invalid graph history")
    best = 0
    epochs = []
    for i, (item, predicted) in enumerate(zip(history, logits, strict=True), start=1):
        measured = ranking(
            data.rows["validation"], predicted, data.answers["validation"]
        )
        if item["epoch"] != i or measured != item["validation"]:
            raise ValueError("Epoch score changed")
        epochs.append(
            dict(
                epoch=i,
                loss=number(item["loss"]),
                seconds=number(item["seconds"]),
                **scores(measured),
            )
        )
        if not best or measured["mrr"] > epochs[best - 1]["mrr"]:
            best = i
        if i - best == 4 and i != len(history):
            raise ValueError("Continued after patience exhausted")
    if (
        best != result["best_epoch"]
        or result["graph"] != history[best - 1]["validation"]
        or (len(history) < 20 and len(history) - best != 4)
    ):
        raise ValueError("Incorrect graph checkpoint")
    durations = load(path / "inference-ms.json")
    if (
        len(durations) != 7
        or any(number(t) <= 0 for t in durations)
        or result["inference_ms"] != median(durations) / len(data.rows["validation"])
    ):
        raise ValueError("Unverified inference time")
    controls = {m: scores(data.control[m]) for m in MODELS[:2]}
    return dict(
        source=data.source,
        seed=data.seed,
        train=len(observed),
        supervised=covered,
        validation=len(data.rows["validation"]),
        history=epochs,
        best_epoch=best,
        scores=dict(**controls, graph=scores(result["graph"])),
        **{
            k: number(result[k])
            for k in ("training_s", "peak_mib", "inference_ms", "build_s")
        },
    )


def summarize(root):
    report = published()
    preflight = load(root / "preflight.json")
    if preflight["s07"] != report["id"]:
        raise ValueError("Outdated S07 run")
    records = []
    for src, seed in JOBS:
        key = f"{src}-{seed}"
        data = cohort(report, src, seed)
        if data.inputs != preflight["inputs"][key]:
            raise ValueError("Preflight identity changed")
        records.append(verify_fit(root / key, data))
    return dict(
        schema=VERSION,
        id=checked_id(root.name),
        s07=report["id"],
        records=records,
        selection=select(records),
    )


def selection(report):
    return dict(
        schema=VERSION,
        id=report["id"],
        s07=report["s07"],
        criterion="mean_validation_mrr",
        selection=report["selection"],
    )


def audit():
    report = load(PUBLIC)
    root = GRAPH_RUNS / checked_id(report["id"])
    expected = summarize(root)
    if (
        load(root / "selection.json") != selection(expected)
        or load(root / "metrics-v1.json") != expected
        or report != expected
    ):
        raise ValueError("Graph publication or validation choice changed")
    print(
        "Verified all six GraphSAGE histories and validation selections", report["id"]
    )
    return report


def freeze(path, value):
    if path.exists():
        if load(path) != value:
            raise ValueError("Cannot replace an existing graph result")
    else:
        with path.open("x") as f:
            json.dump(value, f, allow_nan=False, indent=2)


def publish():
    key = checked_id((GRAPH_RUNS.parent / "latest").read_text().strip())
    root = GRAPH_RUNS / key
    report = summarize(root)
    freeze(root / "selection.json", selection(report))
    freeze(root / "metrics-v1.json", report)
    for r in report["records"]:
        folder = root / f'{r["source"]}-{r["seed"]}'
        model = report["selection"][r["source"]]["default"]
        settings = load(folder / "result.json")["settings"]
        card = [
            f'# GraphSAGE · {r["source"]} · seed {r["seed"]}',
            "",
            f'Graph run {key} paired with S07 {report["s07"]}.',
            "Two mean GraphSAGE layers over event-time neighbors. IDs are join keys only.",
            "Training uses grouped softmax on covered queries. Validation includes candidate misses.",
            f'{r["supervised"]} supervised of {r["train"]} training queries. {r["validation"]} validation queries.',
            f'Selected epoch {r["best_epoch"]}. The cross-seed validation default is {model}.',
            "Offline ranking only. No held-out evaluation or automatic correction.",
            f'Peak process memory {r["peak_mib"]:.2f} MiB. Warm batched inference {r["inference_ms"]:.6f} ms per query.',
            "",
            "| Method | Coverage | Top 1 | Recall@3 | MRR |",
            "|---|---:|---:|---:|---:|",
        ]
        for method, stats in r["scores"].items():
            card.append(
                "| "
                + method
                + " | "
                + " | ".join(f"{stats[k]:.6f}" for k in METRICS)
                + " |"
            )
        (folder / "MODEL_CARD.md").write_text(
            "\n".join(card)
            + "\n\n```json\n"
            + json.dumps(settings, indent=2)
            + "\n```\n"
        )
    atomic(PUBLIC, json.dumps(report, allow_nan=False).encode())
    for source, choice in report["selection"].items():
        print(
            source, choice["default"], {k: v["mrr"] for k, v in choice["means"].items()}
        )


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", action="store_true")
    if parser.parse_args().audit:
        audit()
    else:
        publish()
