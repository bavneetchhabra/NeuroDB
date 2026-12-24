"""S09 gate and single-use test-label reader. Reports use immutable logs only."""

import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from . import blind
from .download import BASE, digest
from .freeze import SEEDS, files, location, prepared, verify_frozen
from .graph_inputs import GRAPH_RUNS, checked_id, load, published
from .graph_report import PUBLIC, selection
from .heldout import csv_rows, save
from .publish import atomic

ROOT = BASE.parent / "s09"
CONTROLS = BASE / "synthetic/controls-v2"


def protocol():
    graph = load(PUBLIC)
    path = GRAPH_RUNS / checked_id(graph["id"]) / "selection.json"
    fixed = load(path)
    if fixed != selection(graph) or fixed["s07"] != published()["id"]:
        raise ValueError("Selection does not match the published graph and baseline")
    return fixed, digest(path)


def lines(file):
    with file.open() as f:
        return [json.loads(line) for line in f]


def source_revision(project):
    import re

    marker = project / "REVISION"
    if marker.exists() and not (project / ".git").exists():
        value = marker.read_text().strip()
        if not re.fullmatch("[0-9a-f]{40}", value):
            raise ValueError("Malformed source revision")
        return value
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True, cwd=project
    ).strip()


def prepare(root, fixed, sha):
    report = published()
    sources = {}
    for src in ("synthetic", "olist", "rel-f1"):
        for seed in SEEDS:
            manifest = verify_frozen(src, seed, training=True)
            if (
                digest(location(src, seed) / "manifest.json")
                != report["inputs"][f"{src}-{seed}"]
            ):
                raise ValueError("S07 split changed")
            sources[src] = manifest["version"]
    from .real_runtime import source_info

    if any(
        r["source"] == "salt" and r["state"] == "complete" for r in report["records"]
    ):
        sources["salt"] = source_info("salt", 42)[1]["source_revision"]
    actual = files(CONTROLS)
    controls = actual.pop("manifest.json")
    if actual != load(CONTROLS / "manifest.json")["files"]:
        raise ValueError("Blind controls changed")
    save(root / "selection.json", fixed)
    observed = lines(CONTROLS / "observed/cases.jsonl")
    fresh, truth = zip(*blind.fresh_cases())
    if len(fresh) < 100 or len({d["case"] for d in [*observed, *fresh]}) != len(
        observed
    ) + len(fresh):
        raise ValueError("Repeated or insufficient blind cases")
    save(root / "observed.json", [*observed, *fresh])
    save(root / "fresh-private.json", truth)
    now = datetime.now(timezone.utc)
    commit = source_revision(Path(__file__).resolve().parents[1])
    save(
        root / "manifest.json",
        dict(
            schema="evidence-v1",
            id=root.name,
            recorded_utc=now.isoformat(),
            commit=commit,
            hardware=f"{platform.machine()} / {platform.system()} {platform.release()} / Python {platform.python_version()}",
            selection_sha256=sha,
            sources=sources,
            controls=controls,
            inputs=report["inputs"],
            code={
                n: digest(Path(__file__).with_name(n))
                for n in (
                    "evaluate.py",
                    "blind.py",
                    "heldout.py",
                    "features.py",
                    "graph_slices.py",
                )
            },
            frozen=len(observed),
            fresh=len(fresh),
        ),
    )


def labels(jobs):
    """Only this stage joins private responses, after all observed predictions exist."""
    truth = {}
    for job in jobs:
        task, src, seed = job["task"], job["source"], job["seed"]
        if task == "runtime":
            continue
        name = ("shared-" if task == "amount" else job.get("prefix", "")) + "test.csv"
        folder = prepared(src, seed) if src == "rel-f1" else location(src, seed)
        file = folder / "private_truth" / name
        if file not in truth:
            truth[file] = csv_rows(file)
        rows = truth[file]
        if task == "ranking":
            answers = (
                {r["row_id"]: r["constructor_id"] for r in rows}
                if src == "rel-f1"
                else {r["event"]: r["link"] for r in rows if r["kind"] == "missing"}
            )
            keys = [r["event"] for r in job["pool"]]
            if len(keys) != len(answers) or set(keys) != set(answers):
                raise ValueError("Mismatched ranking targets")
            job["answers"] = answers
        else:
            errors = {r["event"]: r["kind"] for r in rows}
            if len(errors) != len(rows) or not set(errors) <= set(job["events"]):
                raise ValueError("Unmatched anomaly labels")
            job["kinds"] = [errors.get(event, "") for event in job["events"]]
    return jobs


def open_once(root):
    jobs = load(root / "predictions.json")
    ranks = load(root / "receipt-scores.json")
    data = load(root / "observed.json")
    frozen = lines(CONTROLS / "private_truth/cases.jsonl")
    fresh = load(root / "fresh-private.json")
    truths = {t["case"]: t for t in frozen + fresh}
    if set(truths) != set(ranks) or len(
        {t["seed"] for t in truths.values()} | set(SEEDS)
    ) != len(data) + len(SEEDS):
        raise ValueError("Blind seed collision or missing predictions")
    cases = [dict(data=d, truth=truths[d["case"]], **ranks[d["case"]]) for d in data]
    save(root / "sealed-log.json", dict(jobs=labels(jobs), cases=cases))


def run():
    # Resolve the scorer before any inference or single-use label access.
    from .results import finish

    os.umask(0o077)
    subprocess.run(["make", "graph-audit"], check=True)
    fixed, sha = protocol()
    path = ROOT / "runs"
    path.mkdir(parents=True, exist_ok=True)
    pointer = ROOT / ("run-" + fixed["id"])
    if not pointer.exists() and any(ROOT.glob("run-*")):
        raise ValueError(
            "This test set was already opened for another selection. Restore the original S08 publication and use make evidence."
        )
    if pointer.exists():
        root = path / checked_id(pointer.read_text().strip())
    else:
        root = path / (
            datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:8]
        )
        root.mkdir()
        prepare(root, fixed, sha)
        with pointer.open("x") as f:
            f.write(root.name)
    print("Frozen selection", sha, "S09", root.name, flush=True)
    manifest = load(root / "manifest.json")
    if manifest["selection_sha256"] != sha or load(root / "selection.json") != fixed:
        raise ValueError("Changed selection")
    if not (root / "opened.json").exists():
        for mode, output in [
            ("classic", "classical.json"),
            ("graph", "receipt-scores.json"),
        ]:
            if not (root / output).exists():
                subprocess.run(
                    [sys.executable, "-m", "experiments.heldout", mode, str(root)],
                    check=True,
                )
        if protocol() != (fixed, sha):
            raise ValueError("Selection changed during inference")
        if not (root / "sealed-log.json").exists():
            open_once(root)
        save(root / "opened.json", files(root))
    finish(root)
    atomic(ROOT / "latest", root.name.encode())


if __name__ == "__main__":
    import fcntl

    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()
