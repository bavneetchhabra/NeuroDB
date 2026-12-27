"""Read trusted, version-pinned numeric exports only. No upload controls model paths."""

import json
from hashlib import sha256
from pathlib import Path
from .ranking import PAIR_FIELDS, LOCAL, parse_trees
from .receipt_features import ANOMALY_FIELDS

HERE = Path(__file__).parent
REFERENCE = HERE / "csv-reference.local.json"
FOREST = HERE / "csv-forest.local.json"
FORMAT = "csv-inference-v1"
PREPROCESS = "research-v1/receipt-minute-v1"
FIELDS = {"ranking": PAIR_FIELDS, "anomaly": ANOMALY_FIELDS}


def reference_hash(data):
    return sha256(
        json.dumps(data, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def fingerprint():
    return sha256(
        b"".join(
            (HERE / file).read_bytes()
            for file in ("receipt_features.py", "ranking.py", "forest.py", "drift.py")
        )
    ).hexdigest()


def load_models():
    try:
        meta = json.loads(REFERENCE.read_bytes())
        if (
            meta["format"] != FORMAT
            or meta["code"] != fingerprint()
            or meta["preprocessing"] != PREPROCESS
        ):
            raise ValueError("Version mismatch")
        if (
            not meta["reference"]["features"]
            or not meta["run"]
            or reference_hash(meta["reference"]) != meta["reference_sha256"]
        ):
            raise ValueError("No training reference")
        fields = meta["models"]
        if (
            not all(isinstance(fields[k], dict) for k in (*FIELDS, "runtime"))
            or not all(
                len(r) == 2 and all(type(n) is int for n in r)
                for r in fields["runtime"]["ranges"]
            )
            or len(fields["runtime"]["ranges"]) != 2
        ):
            raise ValueError("Missing descriptor")
        for item in meta.get("offline", []):
            if (
                not all(isinstance(item[k], str) for k in ("source", "task", "version"))
                or not isinstance(item["seed"], int)
                or not isinstance(item["fields"], list)
            ):
                raise ValueError("Invalid offline descriptor")
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return (
            {},
            {},
            dict.fromkeys(
                FIELDS,
                "Training reference or preprocessing version unavailable. Run make csv-models.",
            ),
        )
    models = {}
    errors = {}
    for task, path in (("ranking", LOCAL), ("anomaly", FOREST)):
        try:
            if fields[task]["fields"] != list(FIELDS[task]):
                errors[task] = (
                    "Feature order mismatch. Re-export the trusted checkpoint."
                )
                continue
            payload = path.read_bytes()
            if sha256(payload).hexdigest() != fields[task]["sha256"]:
                raise ValueError("Model fingerprint mismatch")
            if task == "ranking":
                if fields[task]["version"] != fields[task]["sha256"][:16]:
                    raise ValueError("Incorrect ranker version")
                models[task] = (fields[task]["version"], parse_trees(payload))
            else:
                obj = json.loads(payload)
                if (
                    obj["fields"] != list(ANOMALY_FIELDS)
                    or obj["version"] != fields[task]["version"]
                    or len(obj["trees"]) != 128
                    or not 0 < fields[task]["threshold"] <= 1
                    or obj["threshold"] != fields[task]["threshold"]
                ):
                    raise ValueError("Unknown forest")
                models[task] = obj
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            RecursionError,
            OverflowError,
        ):
            errors[task] = (
                "Numeric artifact missing or mismatched. Restore the published S07 export."
            )
    return meta, models, errors
