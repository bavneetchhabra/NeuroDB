"""Shared candidate features. All candidates survive ranking, including tied scores."""

import json
from datetime import datetime
from hashlib import sha256
from math import isfinite, log1p
from pathlib import Path
from struct import pack, unpack

PAIR_FIELDS = (
    "lag_minutes",
    "candidate_count",
    "minutes_after_nearest",
    "spread_minutes",
    "order_hour",
    "log_paise",
)


def pair_inputs(stamp, amount, lags):
    if not lags:
        return []
    minutes = stamp.hour * 60 + stamp.minute
    best = min(lags)
    spread = max(lags) - best
    return [
        [
            lag,
            len(lags),
            lag - best,
            spread,
            ((minutes - lag) % 1440) // 60,
            log1p(amount),
        ]
        for lag in lags
    ]


# Only plain numeric split arrays are served. Deserialization never executes model code.
LOCAL = Path(__file__).with_name("rank.local.json")


def single(value):
    return unpack("f", pack("f", value))[0]


def margin(trees, features):
    values = [single(v) for v in features]
    score = 0.0
    for tree in trees:
        node = 0
        while True:
            feature, limit, left, right = tree[node]
            if left == -1:
                score += limit
                break
            node = left if values[feature] < limit else right
    return score


def parse_trees(payload):
    obj = json.loads(payload)
    if obj["fields"] != list(PAIR_FIELDS) or obj["format"] != "pair-trees-v1":
        raise ValueError("Unsupported rank bundle")
    trees = obj["trees"]
    if not isinstance(trees, list) or not 1 <= len(trees) <= 128:
        raise ValueError("Invalid tree count")
    for tree in trees:
        if not isinstance(tree, list) or not 1 <= len(tree) <= 63:
            raise ValueError("Invalid tree size")
        for i, (feature, value, left, right) in enumerate(tree):
            if (
                not all(type(x) is int for x in (feature, left, right))
                or type(value) not in (float, int)
                or not isfinite(value)
                or abs(value) > 1e9
                or not 0 <= feature < len(PAIR_FIELDS)
                or not (
                    left == right == -1
                    or i < left < len(tree)
                    and i < right < len(tree)
                )
            ):
                raise ValueError("Invalid tree node")
    return trees


def load_ranker(path=None):
    try:
        with (path or LOCAL).open("rb") as f:
            raw = f.read(1_000_001)
        if len(raw) > 1_000_000:
            return None
        return sha256(raw).hexdigest()[:16], parse_trees(raw)
    except (KeyError, OSError, ValueError, TypeError, RecursionError, OverflowError):
        return None


def export_trees(model, validation, expected, path):
    import numpy as np

    source = json.loads(model.get_booster().save_raw(raw_format="json"))["learner"]
    trees = []
    for tree in source["gradient_booster"]["model"]["trees"]:
        trees.append(
            [
                [f, single(t), a, b]
                for f, t, a, b in zip(
                    tree["split_indices"],
                    tree["split_conditions"],
                    tree["left_children"],
                    tree["right_children"],
                    strict=True,
                )
            ]
        )
    payload = json.dumps(dict(format="pair-trees-v1", fields=PAIR_FIELDS, trees=trees))
    restored = parse_trees(payload)
    margins = np.array([margin(restored, x) for x in validation])
    # The constant intercept cancels in every within-payment comparison.
    native = model.predict(np.asarray(validation), output_margin=True)
    offset = float(native[0] - margins[0])
    if not np.allclose(native, margins + offset, atol=1e-5) or not np.allclose(
        1 / (1 + np.exp(-margins - offset)), expected, atol=1e-5
    ):
        raise ValueError("Portable score mismatch")
    path.write_text(payload)


def candidate_scores(finding, version, ranker):
    """Scores are annotations on completed evidence. No changes to feasibility or solver order."""
    if not ranker or version != ranker[0] or finding["kind"] != "missing_link":
        return {}
    options = finding["candidates"]
    evidence = finding["evidence"]
    values = pair_inputs(
        datetime.fromisoformat(evidence["captured_at"]),
        evidence["amount_paise"],
        [c["lag_seconds"] / 60 for c in options],
    )
    return {
        c["order_id"]: margin(ranker[1], v)
        for c, v in zip(options, values, strict=True)
    }
