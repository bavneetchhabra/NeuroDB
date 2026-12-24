"""Reproducible QueryMind measurements. A failed trial is retained and never yields a label."""

import csv
import json
import os
import subprocess
from datetime import datetime, UTC
from random import Random
from uuid import uuid4

from apps.api.neurodb.workloads import grid, parameters, PROTOCOL
from apps.api.neurodb.metrics import features, decide, summarize, VARIANTS
from .download import BASE, digest
from .freeze import SEEDS, location, verify_frozen

ROOT = BASE.parent / "s07" / PROTOCOL
FIELDS = (
    "total_cost",
    "estimated_rows",
    "width",
    "depth",
    "nodes",
    "joins",
    "scans",
    "sorts",
)


def inputs(seed):
    info = verify_frozen("synthetic", seed, training=True)
    folder = location("synthetic", seed) / "observed"
    files = [folder / "orders-train.csv", folder / "train.csv"]
    if info["version"] != "research-v1":
        raise ValueError("Expected research-v1")
    return files, [digest(file) for file in files]


def check(record, seed, key, checks):
    if (
        record["state"],
        record["grid"],
        record["generator"],
        record["input_hashes"],
        record["group"],
        record["seed"],
    ) != ("complete", PROTOCOL, "research-v1", checks, key, seed):
        raise ValueError("Invalid runtime provenance")
    params = parameters(key, seed)
    if (
        record["parameters"] != json.loads(json.dumps(params).replace("+00:00", "Z"))
        or record["variant"] != VARIANTS[params["template"]]
    ):
        raise ValueError("Unexpected timing parameters")
    outcome = decide(record)
    if outcome["decision"] not in ("consider", "keep baseline") or any(
        record.get(key) != value for key, value in outcome.items()
    ):
        raise ValueError("Invalid pairs or inconsistent timing decision")
    for phase in ("reads", "writes", "placebo"):
        if record[phase] != summarize(record[phase]["pairs"]):
            raise ValueError("Invalid sample statistics")
    for side in "ab":
        plan = record["plans"][side]
        if (
            plan["features"] != features(plan["estimate"])
            or "Execution Time" not in plan["instrumented"]
        ):
            raise ValueError("Missing plan evidence")


def measure(seed):
    paths, checks = inputs(seed)
    folder = ROOT / str(seed)
    folder.mkdir(parents=True, exist_ok=True)
    keys = []
    for key in grid():
        file = folder / (key + ".json")
        if file.exists():
            check(json.loads(file.read_text()), seed, key, checks)
        else:
            keys.append(key)
    if not keys:
        print("Verified cached grid", seed)
        return
    Random(seed).shuffle(keys)
    data = dict(seed=seed, keys=keys)
    for name, path in zip(("orders", "captures"), paths):
        with path.open(newline="") as source:
            data[name] = list(csv.DictReader(source))
    cmd = [
        "docker",
        "compose",
        "run",
        "--rm",
        "--no-deps",
        "-T",
        "worker",
        "python",
        "-m",
        "neurodb.grid_worker",
    ]
    with subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as proc:
        json.dump(data, proc.stdin)
        proc.stdin.close()
        for key in keys:
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("Worker ended before " + key)
            record = json.loads(line)
            record.update(
                input_hashes=checks, recorded_utc=datetime.now(UTC).isoformat()
            )
            file = folder / (key + ".json")
            try:
                check(record, seed, key, checks)
            except Exception:
                (folder / (key + ".failed-" + uuid4().hex + ".json")).write_text(
                    json.dumps(record)
                )
                proc.terminate()
                raise
            with file.open("x") as f:
                json.dump(record, f)
            print(seed, key, record["state"], flush=True)
        if proc.wait():
            raise RuntimeError("Worker exited unsuccessfully")


if __name__ == "__main__":
    os.umask(0o077)
    for seed in SEEDS:
        measure(seed)


def pre_execution(plan, counts):
    """A closed list parsed from the plain estimate. No instrumented plan or execution fields."""
    stats = features(plan["estimate"])
    return [stats[key] for key in FIELDS] + [counts["capture"], counts["store_order"]]


def training_table():
    """Keep all seeds, A/B sides and repeats of a workload together. No reserved measurements returned."""
    rows = []
    hardware = set()
    for seed in SEEDS:
        _, checks = inputs(seed)
        for key, (split, template, _, _) in grid().items():
            if split == "reserved":
                continue
            file = ROOT / str(seed) / (key + ".json")
            if not file.exists():
                return []
            record = json.loads(file.read_text())
            check(record, seed, key, checks)
            environment = {
                k: record[k]
                for k in ("machine", "cpus", "postgres", "settings", "system")
            }
            hardware.add(json.dumps(environment, sort_keys=True))
            for side in "ab":
                rows.append(
                    dict(
                        group=key,
                        template=template,
                        seed=seed,
                        split=split,
                        variant=record["variant"] if side == "b" else "baseline",
                        environment=environment,
                        parameters=record["parameters"],
                        values=pre_execution(record["plans"][side], record["counts"]),
                        median_ms=record["reads"][side]["median_ms"],
                        evidence=digest(file),
                    )
                )
    if len(hardware) != 1:
        raise ValueError("Mixed hardware or PostgreSQL settings")
    return rows
