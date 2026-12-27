"""Generate verified, synthetic-only validation summaries and training cover for live explanations."""

import json
from pathlib import Path
import joblib
import numpy as np
import shap
import xgboost as xgb

from apps.api.neurodb.attribution import explain
from apps.api.neurodb.ranking import PAIR_FIELDS, load_ranker
from .training_data import examples
from .features import ANOMALY_FIELDS
from .runtime import FIELDS, training_table
from .publish import RUNS, atomic, digest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps/web/src"
API = ROOT / "apps/api/neurodb"


def load(path):
    return json.loads(path.read_text())


def pack(obj):
    return json.dumps(obj, allow_nan=False, separators=(",", ":")).encode()


def build():
    run = load(WEB / "models.local.json")["id"]
    if not run or Path(run).name != run:
        raise ValueError("Invalid run")
    root = RUNS / run
    records = load(root / "metrics-v1.json")["records"]
    _, valid = examples("synthetic", 42)
    rank = load_ranker()
    if not rank:
        raise ValueError("Publish the ranking model first")
    version, trees = rank
    result = {}
    for task, fields in (
        ("ranking", PAIR_FIELDS),
        ("runtime", FIELDS + ("capture_rows", "order_rows")),
        ("anomaly", ANOMALY_FIELDS),
    ):
        record = next(
            r
            for r in records
            if (r["task"], r["source"], r["seed"]) == (task, "synthetic", 42)
        )
        folder = root / f"{task}-synthetic-42"
        if record["fields"] != list(fields) or record["state"] != "complete":
            raise ValueError("Unavailable model or changed preprocessing")
        for file, h in record["artifacts"].items():
            if Path(file).name != file or digest(folder / file) != h:
                raise ValueError("Artifact mismatch")
        extra = {}
        if task == "ranking":
            if digest(folder / "rank.json") != digest(API / "rank.local.json"):
                raise ValueError("Live ranker differs")
            rows = [r for r in valid if r["missing"]]
            if load(folder / "candidates.json")["validation"] != [
                dict(event=r["event"], candidates=r["candidates"]) for r in rows
            ]:
                raise ValueError("Changed candidates")
            x = np.asarray([v for r in rows for v in r["pairs"]])
            model = xgb.XGBClassifier()
            scale = "Raw pair score, constant intercept removed"
        elif task == "runtime":
            data = load(folder / "runtime-table.json")
            if data != training_table():
                raise ValueError("Changed measurements")
            cases = [r for r in data if r["split"] == "validation"]
            x = np.asarray([r["values"] for r in cases])
            model = xgb.XGBRegressor()
            scale = "log(1 + runtime in ms)"
        else:
            x = np.asarray([r["values"] for r in valid])
            # Only the trusted, local, checksum-verified S07 pipeline is deserialized.
            pipeline = joblib.load(folder / "forest.joblib")
            model = pipeline[-1]
            scale = "Mean isolation path length · shorter paths indicate higher anomaly scores"
        if task != "anomaly":
            model.load_model(folder / "model.json")
            inputs = x
            output = model.predict(x, output_margin=True).astype(float)
        else:
            inputs = pipeline[:-1].transform(x)
            size = model.max_samples_
            normalizer = 2 * (np.log(size - 1) + np.euler_gamma) - 2 * (size - 1) / size
            anomaly = -pipeline.score_samples(x)
            output = -normalizer * np.log2(anomaly)
            extra["anomaly"] = anomaly
        tool = shap.TreeExplainer(model, feature_perturbation="tree_path_dependent")
        effects = np.asarray(
            tool.shap_values(inputs, check_additivity=True), dtype=float
        )
        base = float(np.asarray(tool.expected_value).item())
        np.testing.assert_allclose(
            base + effects.sum(axis=1), output, atol=2e-5, rtol=1e-5
        )
        if task == "ranking":
            source = json.loads(model.get_booster().save_raw(raw_format="json"))[
                "learner"
            ]
            covers = [
                t["sum_hessian"] for t in source["gradient_booster"]["model"]["trees"]
            ]
            live = [explain(trees, covers, row) for row in x]
            np.testing.assert_allclose([v["effects"] for v in live], effects, atol=2e-5)
            intercept = base - live[0]["base"]
            base -= intercept
            output -= intercept
            np.testing.assert_allclose([v["output"] for v in live], output, atol=2e-5)
        elif task == "runtime":
            extra["milliseconds"] = np.maximum(0, np.expm1(output))
            extra["actual"] = np.array([r["median_ms"] for r in cases])
            np.testing.assert_allclose(
                extra["milliseconds"],
                [v["xgboost_ms"] for v in load(folder / "validation-predictions.json")],
                atol=1e-5,
            )
        sample = []
        for i in range(len(x) if task == "runtime" else min(6, len(x))):
            sample.append(
                dict(
                    base=base,
                    values=x[i].tolist(),
                    effects=effects[i].tolist(),
                    output=float(output[i]),
                    **{k: float(vals[i]) for k, vals in extra.items()},
                )
            )
        result[task] = dict(
            fields=list(fields),
            importance=np.abs(effects).mean(axis=0).tolist(),
            n=len(x),
            scale=scale,
            sample=sample,
            version=version
            if task == "ranking"
            else record["artifacts"][
                "forest.joblib" if task == "anomaly" else "model.json"
            ][:16],
        )
        print(
            task,
            len(x),
            "maximum additive residual",
            float(max(abs(output - base - effects.sum(axis=1)))),
        )
    atomic(API / "covers.local.json", pack(dict(version=version, covers=covers)))
    atomic(
        WEB / "explain.local.json",
        pack(dict(run=run, library=shap.__version__, models=result)),
    )


if __name__ == "__main__":
    build()
