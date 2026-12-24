"""Preflight every cohort before fitting the first network, then isolate memory measurements."""

import argparse
from datetime import UTC, datetime
import json
import os
import subprocess
import sys
from uuid import uuid4

from .download import digest
from .graph_inputs import GRAPH_RUNS, JOBS, WEB, checked_id, load, preflight


def signature(folder):
    rows = []
    for src, seed in JOBS:
        path = folder / f"{src}-{seed}"
        record = load(path / "result.json")
        epochs = load(path / "epochs.json")
        rows.append(
            (
                [{k: v for k, v in r.items() if k != "seconds"} for r in epochs],
                record["inputs"],
                record["best_epoch"],
                record["graph"],
                digest(path / "validation-logits.json"),
            )
        )
    return rows


def run(replay=False):
    prior = (
        GRAPH_RUNS / checked_id(load(WEB / "graph.local.json")["id"])
        if replay
        else None
    )
    audit = preflight()
    key = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
    folder = GRAPH_RUNS / key
    folder.mkdir(parents=True)
    (folder / "preflight.json").write_text(json.dumps(audit, indent=2))
    print("Graph run", key, flush=True)
    for src, seed in JOBS:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "experiments.graph_fit",
                key,
                audit["s07"],
                src,
                str(seed),
            ],
            env=dict(
                os.environ,
                OMP_NUM_THREADS="1",
                MKL_NUM_THREADS="1",
                OPENBLAS_NUM_THREADS="1",
            ),
            check=True,
        )
    if replay:
        if signature(prior) != signature(folder):
            raise ValueError("Replay differs. Both runs retained for inspection.")
        print(
            "Reproduced epoch losses, validation scores, logits and checkpoints",
            prior.name,
            key,
        )
    else:
        (GRAPH_RUNS.parent / "latest").write_text(key + "\n")
        print("Completed six fits", key)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true")
    run(parser.parse_args().replay)
