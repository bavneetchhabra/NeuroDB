"""Send only the fixed training projection to a one-off QueryMind worker, preserve every attempt."""

import csv
import io
import json
import os
import subprocess
from datetime import UTC, datetime
from uuid import uuid4

from apps.api.neurodb.metrics import decide, summarize
from .download import HERE, digest
from .freeze import SEEDS, location, verify_frozen

LOG = HERE.parent / "artifacts/s06_5/trials"


def validate(record, source, seed, rows):
    if (
        record.get("protocol"),
        record.get("state"),
        record.get("source"),
        record.get("seed"),
        record.get("split"),
        record.get("rows"),
    ) != ("source-lab-v1", "complete", source, seed, "train", rows):
        raise ValueError("Missing or mismatched workload")
    outcome = decide(record)
    if outcome["decision"] not in ("consider", "keep baseline") or any(
        record.get(k) != v for k, v in outcome.items()
    ):
        raise ValueError("Invalid evidence")
    for phase in ("placebo", "reads", "writes"):
        block = record[phase]
        if summarize(block["pairs"]) != block:
            raise ValueError("Mismatched sample statistics")
    for side in "ab":
        plan = record["plans"][side]
        if (
            "total_cost" not in plan["features"]
            or "Execution Time" not in plan["instrumented"]
        ):
            raise ValueError("Incomplete plan")


def benchmark(source, seed):
    if source not in ("olist", "rel-f1"):
        raise ValueError("Unapproved workload")
    report = verify_frozen(source, seed)
    source_file = location(source, seed) / "observed/train.csv"
    projection = io.StringIO()
    writer = csv.writer(projection)
    with source_file.open(newline="") as f:
        for r in csv.DictReader(f):
            writer.writerow(
                (r["amount"], r["method"]) if source == "olist" else (r["day"],)
            )
    LOG.mkdir(parents=True, exist_ok=True)
    key = uuid4().hex
    path = LOG / (key + ".json")
    recorded = datetime.now(UTC).isoformat()
    command = [
        "docker",
        "compose",
        "run",
        "--rm",
        "--no-deps",
        "-T",
        "worker",
        "python",
        "-m",
        "neurodb.source_lab",
        source,
        str(seed),
    ]
    try:
        res = subprocess.run(
            command,
            input=projection.getvalue(),
            capture_output=True,
            text=True,
            timeout=300,
        )
        record = json.loads(res.stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        record = dict(
            state="failed", error=type(exc).__name__, source=source, seed=seed
        )
        if isinstance(exc, json.JSONDecodeError):
            print(res.stderr[-400:])
    record.update(
        id=key,
        recorded_utc=recorded,
        source_revision=report["version"],
        input_hash=digest(source_file),
        workload_group=source + "-v1-train",
        command=command,
    )
    with path.open("x") as out:
        json.dump(record, out, indent=2)
    print(
        source, seed, path.name, record.get("error", record.get("decision")), flush=True
    )
    validate(record, source, seed, report["splits"]["train"])
    print(
        "Median ms",
        record["reads"]["a"]["median_ms"],
        record["reads"]["b"]["median_ms"],
        "added bytes",
        record["index_bytes"],
        flush=True,
    )
    return path


if __name__ == "__main__":
    os.umask(0o077)
    failed = []
    for src in ("olist", "rel-f1"):
        for seed in SEEDS:
            try:
                benchmark(src, seed)
            except (ValueError, KeyError) as exc:
                print(src, seed, str(exc))
                failed.append((src, seed))
    if failed:
        raise SystemExit(f"Incomplete evidence for {failed}")
