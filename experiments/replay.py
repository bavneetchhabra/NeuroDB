"""T24. Refit against the exact same measurements and compare every metric and history."""

import json
import os
from threadpoolctl import threadpool_limits

from .train import RUNS, train
from .download import HERE


def signature(root):
    data = json.loads((root / "metrics-v1.json").read_text())
    return dict(
        inputs=data["inputs"],
        experiments=[
            {k: v for k, v in row.items() if k not in ("seconds", "artifacts")}
            for row in data["records"]
        ],
    )


if __name__ == "__main__":
    os.umask(0o077)
    reference = (
        RUNS
        / json.loads((HERE.parent / "apps/web/src/models.local.json").read_text())["id"]
    )
    with threadpool_limits(limits=1):
        other = train()
    if signature(reference) != signature(other):
        raise ValueError("Training replay mismatch. Retain both runs for inspection.")
    print("Reproduced metrics and training curves", reference.name, other.name)
