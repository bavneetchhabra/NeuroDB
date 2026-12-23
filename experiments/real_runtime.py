"""Measure or recheck real workloads, retaining failures and validating every source independently."""

import argparse
import csv
import json
import os
import subprocess
import tempfile
from datetime import datetime, UTC
from random import Random
from uuid import uuid4

from apps.api.neurodb.real_workloads import PUBLIC, REAL, VERSION, grid
from apps.api.neurodb.metrics import features
from .download import BASE, digest
from .freeze import SEEDS, location, verify_frozen
from .measure import validate
from .runtime import FIELDS

ROOT = BASE.parent / "s07" / VERSION


def source_info(source, seed):
    if source not in REAL or seed not in SEEDS:
        raise ValueError("Unsupported source or seed")
    if source == "salt":
        from .salt import verified, VERSION as release, raw

        manifest = verified()
        if not manifest or manifest["days"] < max(
            params["high"] for _, _, params in grid("salt").values()
        ):
            raise ValueError(
                "SALT requires verified access and history covering the fixed windows"
            )
        path = raw("salt").parent / release / "train.csv"
        return path, dict(
            input_hash=digest(path),
            source_revision=manifest["revision"],
            rows=manifest["split"]["train"],
        )
    manifest = verify_frozen(source, seed, training=True)
    path = location(source, seed) / "observed/train.csv"
    return path, dict(
        input_hash=digest(path),
        source_revision=manifest["version"],
        rows=manifest["splits"]["train"],
    )


def projection(source, path, stream):
    if source not in REAL:
        raise ValueError("Unsupported projection")
    writer = csv.writer(stream)
    fields = {
        "olist": ("amount", "method"),
        "rel-f1": ("day",),
        "salt": ("day_offset", "items"),
    }[source]
    with path.open(newline="") as f:
        for r in csv.DictReader(f):
            writer.writerow([r[k] for k in fields])


def check(record, source, seed, key, info):
    partition, template, params = grid(source)[key]
    expected = dict(
        **info,
        template=template,
        group=key,
        partition=partition,
        grid=VERSION,
        variant={"olist": "amount_band", "rel-f1": "race_date", "salt": "document_day"}[
            source
        ],
        parameters=json.loads(json.dumps(params, default=str))
    )
    if any(record.get(k) != v for k, v in expected.items()):
        raise ValueError("Source, grid, measured parameters or revision mismatch")
    validate(record, source, seed, info["rows"])
    for plan in (record["plans"]["a"], record["plans"]["b"]):
        if plan["features"] != features(plan["estimate"]):
            raise ValueError("Plan features changed")


def measure(source, seed):
    path, info = source_info(source, seed)
    directory = ROOT / source / str(seed)
    directory.mkdir(parents=True, exist_ok=True)
    keys = []
    for key in grid(source):
        file = directory / (key + ".json")
        if file.exists():
            check(json.loads(file.read_text()), source, seed, key, info)
        else:
            keys.append(key)
    if not keys:
        print("Verified cached grid", source, seed)
        return
    Random(seed).shuffle(keys)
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
        "neurodb.real_grid_worker",
        source,
        str(seed),
        *keys,
    ]
    with tempfile.TemporaryFile(mode="w+", dir=directory, newline="") as stream:
        projection(source, path, stream)
        stream.seek(0)
        with subprocess.Popen(
            command, stdin=stream, stdout=subprocess.PIPE, text=True
        ) as process:
            for key in keys:
                file = directory / (key + ".json")
                record = dict(state="failed", error="worker_interrupted")
                try:
                    line = process.stdout.readline()
                    if not line:
                        raise RuntimeError("No measurement received")
                    record = json.loads(line)
                    record.update(
                        input_hash=info["input_hash"],
                        source_revision=info["source_revision"],
                        recorded_utc=datetime.now(UTC).isoformat(),
                    )
                    check(record, source, seed, key, info)
                except Exception:
                    file.with_suffix(".failed-" + uuid4().hex + ".json").write_text(
                        json.dumps(record)
                    )
                    process.terminate()
                    raise
                with file.open("x") as f:
                    json.dump(record, f, allow_nan=False)
                print(source, seed, key, record["state"], flush=True)
            if process.wait():
                raise RuntimeError("Worker failed")


def training_table(source):
    if source not in REAL:
        raise ValueError("Unknown real source")
    if not (ROOT / source).is_dir():
        return []
    rows = []
    environments = set()
    for seed in SEEDS:
        _, info = source_info(source, seed)
        for key, (partition, template, _) in grid(source).items():
            if partition == "reserved":
                continue
            file = ROOT / source / str(seed) / (key + ".json")
            if not file.exists():
                return []
            record = json.loads(file.read_text())
            check(record, source, seed, key, info)
            environment = {
                k: record[k]
                for k in ("machine", "cpus", "postgres", "settings", "system")
            }
            environments.add(json.dumps(environment, sort_keys=True))
            for side in "ab":
                stats = features(record["plans"][side]["estimate"])
                rows.append(
                    dict(
                        source=source,
                        group=key,
                        template=template,
                        seed=seed,
                        split=partition,
                        variant=record["variant"] if side == "b" else "baseline",
                        environment=environment,
                        parameters=record["parameters"],
                        values=[stats[k] for k in FIELDS] + [info["rows"]],
                        median_ms=record["reads"][side]["median_ms"],
                        evidence=digest(file),
                    )
                )
    if len(environments) != 1:
        raise ValueError("Cannot combine different lab environments")
    return rows


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=REAL)
    args = parser.parse_args()
    for src in ([args.source] if args.source else PUBLIC):
        for seed in SEEDS:
            measure(src, seed)
        print(
            "Verified nonreserved timing rows",
            src,
            len(training_table(src)),
            flush=True,
        )
