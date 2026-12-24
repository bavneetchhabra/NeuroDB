"""Run native XGBoost in a fresh process separate from PyTorch. Read only numeric features."""

import json
import sys

from .graph_inputs import JOBS, RUNS, checked_id
from .download import digest


def predict_pairs(folder, pairs):
    import numpy as np
    from xgboost import XGBClassifier

    model = XGBClassifier(n_jobs=1)
    model.load_model(folder / "model.json")
    return model.predict_proba(np.asarray(pairs))[:, 1].tolist()


if __name__ == "__main__":
    run, src, seed, checksum = sys.argv[1:]
    if (src, int(seed)) not in JOBS:
        raise ValueError("Unknown source or seed")
    folder = RUNS / checked_id(run) / f"ranking-{src}-{int(seed)}"
    if digest(folder / "model.json") != checksum:
        raise ValueError("S07 model changed")
    print(json.dumps(predict_pairs(folder, json.load(sys.stdin)), allow_nan=False))
