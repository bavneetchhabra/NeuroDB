"""S07. Fit independent CPU baselines. Only validation scores are exported."""

import json
import os
import platform
import sys
from datetime import UTC, datetime
from statistics import median
from time import perf_counter
from uuid import uuid4

import joblib
import numpy as np
import sklearn
import xgboost as xgb
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from apps.api.neurodb.ranking import PAIR_FIELDS
from .download import BASE, digest
from .features import ANOMALY_FIELDS, F1_FIELDS
from .freeze import SEEDS, location
from .runtime import FIELDS, training_table
from . import real_runtime
from .training_data import amount_sets, examples, targets
from .validation import at_budget, ranking, regression

RUNS = BASE.parent / "s07" / "runs"
BOOST = dict(
    n_estimators=64,
    max_depth=4,
    learning_rate=0.07,
    subsample=0.9,
    colsample_bytree=0.9,
    tree_method="hist",
    n_jobs=1,
)
SCHEMA = "baselines-v1"


def save(file, data):
    file.write_text(json.dumps(data, allow_nan=False, indent=2, sort_keys=True) + "\n")


def detect(folder, seed, fields, train, valid, labels):
    if not labels or not train or not valid:
        return dict(state="pending", reason="Insufficient anomaly labels")
    if not set(labels) <= {r["event"] for r in valid}:
        raise ValueError("Unmatched anomaly labels")
    model = make_pipeline(
        StandardScaler(),
        IsolationForest(n_estimators=128, max_samples=256, random_state=seed, n_jobs=1),
    )
    model.fit([r["values"] for r in train])
    values = [r["values"] for r in valid]
    scores = (-model.score_samples(values)).tolist()
    kinds = [labels.get(r["event"], "") for r in valid]
    rules = [r["rule"] for r in valid]
    trained, weights = at_budget(kinds, scores)
    baseline, _ = at_budget(kinds, rules)
    trained["extra_hits"] = sum(
        w for w, k, r in zip(weights, kinds, rules) if k and not r
    )
    normal = [x[0] for x, k in zip(values, kinds) if not k]
    upper = np.quantile(normal, 0.95)
    stress = [w for w, k, x in zip(weights, kinds, values) if not k and x[0] >= upper]
    trained["ordinary_high_value_review_rate"] = sum(stress) / len(stress)
    joblib.dump(model, folder / "forest.joblib", compress=3)
    return dict(
        state="complete",
        train=len(train),
        validation=len(valid),
        positives=len(labels),
        fields=fields,
        steps=128,
        parameters=dict(trees=128, max_samples=256, review_rate=0.05),
        scores=dict(rules=baseline, forest=trained),
    )


def rank(folder, seed, fields, train, valid, train_targets, valid_targets):
    train = [r for r in train if r["missing"]]
    valid = [r for r in valid if r["missing"]]
    for rows, answers in [(train, train_targets), (valid, valid_targets)]:
        if {r["event"] for r in rows} != set(answers):
            raise ValueError("Mask mismatch")
    # S08 can reuse the exact observed masks, order and candidate pools for a fair comparison.
    save(
        folder / "candidates.json",
        {
            part: [{"event": r["event"], "candidates": r["candidates"]} for r in rows]
            for part, rows in [("train", train), ("validation", valid)]
        },
    )
    # The observed candidate pool is fixed before looking up any labels.
    X = []
    y = []
    for r in train:
        X.extend(r["pairs"])
        y.extend(int(k == train_targets[r["event"]]) for k in r["candidates"])
    val_x = [x for r in valid for x in r["pairs"]]
    if len(set(y)) < 2 or not val_x:
        return dict(state="pending", reason="Insufficient candidate labels")
    booster = xgb.XGBClassifier(**BOOST, random_state=seed, eval_metric="logloss")
    booster.fit(np.asarray(X), y, eval_set=[(np.asarray(X), y)], verbose=False)
    booster.save_model(folder / "model.json")
    pred = booster.predict_proba(np.asarray(val_x))[:, 1].tolist()
    scores = []
    offset = 0
    for r in valid:
        end = offset + len(r["pairs"])
        scores.append(pred[offset:end])
        offset = end
    baseline = ranking(valid, [r["baseline"] for r in valid], valid_targets)
    trained = ranking(valid, scores, valid_targets)
    if fields == PAIR_FIELDS:
        # Export only the compact tree splits and leaves. Verify the non-executable scorer.
        from apps.api.neurodb.ranking import export_trees

        export_trees(booster, val_x, pred, folder / "rank.json")
    return dict(
        state="complete",
        train=len(train),
        validation=len(valid),
        train_pairs=len(X),
        validation_pairs=len(val_x),
        absent_train=len(train) - sum(y),
        fields=fields,
        steps=BOOST["n_estimators"],
        parameters=BOOST,
        history=booster.evals_result()["validation_0"]["logloss"],
        scores=dict(baseline=baseline, xgboost=trained),
    )


def runtime(folder, seed, source="synthetic"):
    rows = (
        training_table()
        if source == "synthetic"
        else real_runtime.training_table(source)
    )
    train = [r for r in rows if r["split"] == "train"]
    valid = [r for r in rows if r["split"] == "validation"]
    groups = [{r["group"] for r in subset} for subset in (train, valid)]
    if groups[0] & groups[1]:
        raise ValueError("Repeated configuration crossed a split")
    if len(groups[0]) < 12 or len(groups[1]) < 4:
        return dict(
            state="pending", reason="Insufficient distinct measured configurations"
        )
    save(folder / "runtime-table.json", rows)
    X = np.asarray([r["values"] for r in train])
    V = np.asarray([r["values"] for r in valid])
    y = np.asarray([r["median_ms"] for r in train])
    target = [r["median_ms"] for r in valid]
    by_template = {
        k: median(r["median_ms"] for r in train if r["template"] == k)
        for k in {r["template"] for r in train}
    }
    naive = [by_template[r["template"]] for r in valid]
    cost = LinearRegression().fit(X[:, :1], y)
    linear = cost.predict(V[:, :1]).clip(min=0).tolist()
    model = xgb.XGBRegressor(
        **BOOST, random_state=seed, objective="reg:squarederror", eval_metric="rmse"
    )
    model.fit(X, np.log1p(y), eval_set=[(X, np.log1p(y))], verbose=False)
    pred = np.expm1(model.predict(V)).clip(min=0).tolist()
    model.save_model(folder / "model.json")
    save(
        folder / "validation-predictions.json",
        [
            dict(
                group=r["group"],
                seed=r["seed"],
                variant=r["variant"],
                median_ms=y0,
                template_ms=y1,
                cost_ms=y2,
                xgboost_ms=y3,
            )
            for r, y0, y1, y2, y3 in zip(
                valid, target, naive, linear, pred, strict=True
            )
        ],
    )
    save(
        folder / "baselines.json",
        dict(
            medians=by_template,
            slope=float(cost.coef_[0]),
            intercept=float(cost.intercept_),
        ),
    )
    return dict(
        state="complete",
        fields=FIELDS
        + (
            ("capture_rows", "order_rows")
            if source == "synthetic"
            else ("observation_rows",)
        ),
        train=len(train),
        validation=len(valid),
        train_groups=len(groups[0]),
        validation_groups=len(groups[1]),
        steps=BOOST["n_estimators"],
        parameters=BOOST,
        history=model.evals_result()["validation_0"]["rmse"],
        scores=dict(
            median=regression(target, naive),
            cost=regression(target, linear),
            xgboost=regression(target, pred),
        ),
    )


def train():
    key = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
    root = RUNS / key
    root.mkdir(parents=True)
    report = dict(
        schema=SCHEMA,
        id=key,
        hardware=platform.machine(),
        python=sys.version.split()[0],
        numpy=np.__version__,
        sklearn=sklearn.__version__,
        xgboost=xgb.__version__,
        records=[],
        inputs={},
        source_code={
            p.name: digest(p)
            for p in [
                *sorted((BASE.parent.parent / "experiments").glob("*.py")),
                *sorted((BASE.parent.parent / "apps/api/neurodb").glob("*.py")),
            ]
        },
    )
    print("Run", key, flush=True)

    def run(task, src, seed, fit):
        job = f"{task}-{src}-{seed}"
        folder = root / job
        folder.mkdir()
        start = perf_counter()
        try:
            result = fit(folder)
        except Exception as exc:
            save(
                folder / "failure.json",
                dict(error=type(exc).__name__, task=task, source=src, seed=seed),
            )
            raise
        result.update(
            task=task,
            source=src,
            seed=seed,
            seconds=round(perf_counter() - start, 5),
            artifacts={p.name: digest(p) for p in folder.iterdir()},
        )
        report["records"].append(result)
        save(root / "metrics-v1.json", report)
        print(job, result["state"], result.get("validation"), flush=True)

    for seed in SEEDS:
        for src in ("synthetic", "olist", "rel-f1"):
            report["inputs"][f"{src}-{seed}"] = digest(
                location(src, seed) / "manifest.json"
            )
        for src in ("synthetic", "olist"):
            run(
                "amount",
                src,
                seed,
                lambda folder: detect(
                    folder, seed, ("log_amount",), *amount_sets(src, seed)
                ),
            )
        for src in ("synthetic", "rel-f1"):
            train, valid = examples(src, seed)
            answers, _ = targets(src, seed, "train")
            held, labels = targets(src, seed, "validation")
            if src == "synthetic":
                run(
                    "anomaly",
                    src,
                    seed,
                    lambda folder: detect(
                        folder, seed, ANOMALY_FIELDS, train, valid, labels
                    ),
                )
            fields = PAIR_FIELDS if src == "synthetic" else F1_FIELDS
            run(
                "ranking",
                src,
                seed,
                lambda folder: rank(folder, seed, fields, train, valid, answers, held),
            )
    run("runtime", "synthetic", 42, lambda folder: runtime(folder, 42))
    for src in real_runtime.REAL:
        if src == "salt":
            if not (real_runtime.ROOT / "salt").is_dir():
                continue
            from .salt import VERSION, manifest_digest

            report["inputs"][VERSION] = manifest_digest()
        run("runtime", src, 42, lambda folder: runtime(folder, 42, src))
    return root


if __name__ == "__main__":
    os.umask(0o077)
    with threadpool_limits(limits=1):
        train()
