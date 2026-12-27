"""Numeric-only evaluator for the published StandardScaler → IsolationForest pipeline."""

from math import isfinite
from .ranking import single
from .attribution import explain
from .receipt_features import ANOMALY_FIELDS


def transform(bundle, values):
    if len(values) != len(ANOMALY_FIELDS) or not all(map(isfinite, values)):
        raise ValueError("Incomplete feature vector")
    return [
        single((v - m) / s)
        for v, m, s in zip(values, bundle["mean"], bundle["scale"], strict=True)
    ]


def score(bundle, values):
    x = transform(bundle, values)
    depth = 0.0
    for tree in bundle["trees"]:
        i = 0
        while True:
            j, t, a, b = tree[i]
            if a == -1:
                depth += t
                break
            i = a if x[j] <= t else b
    return 2 ** (-depth / bundle["normalizer"])


def why(bundle, values):
    result = explain(
        bundle["trees"], bundle["covers"], transform(bundle, values), forest=True
    )
    result.update(
        values=values, anomaly=2 ** (-result["output"] / bundle["normalizer"])
    )
    return result
