"""Audit local copies and publish only whitelisted counts for the next web build."""

import argparse
import csv
import json

from .download import HERE, SOURCES, raw, verify

SPLITS = ("train", "validation", "test")


def read(path):
    with path.open(newline="") as file:
        rows = csv.reader(file)
        next(rows)
        return list(rows)


def audit(source, seed):
    info = SOURCES[source]
    for name, checksum in info["files"].items():
        verify(raw(source) / name, checksum)
    path = raw(source).parent / ("prepared-v1-" + str(seed))
    profile = json.loads((path / "profile.json").read_text())
    if (profile["version"], profile["seed"], profile["source"]) != (
        info["version"],
        seed,
        source,
    ):
        raise ValueError("Mismatched source or seed")
    seen = set()
    sizes = {}
    masked = {}
    last = None
    for split in SPLITS:
        clean, observed, truth = (
            read(path / layer / (split + ".csv"))
            for layer in ("clean", "observed", "private_truth")
        )
        previous = last
        groups = {}
        hidden = {}
        keys = set()
        for original, visible in zip(clean, observed, strict=True):
            key, day = original[:2]
            if (
                key in keys
                or original[:-1] != visible[:-1]
                or visible[-1] not in ("", original[-1])
            ):
                raise ValueError("Invalid modified row")
            keys.add(key)
            if previous and day < previous:
                raise ValueError("Chronological split violation")
            last = max(last or day, day)
            group = original[-1] if source == "olist" else original[2]
            if group in seen or groups.setdefault(group, not visible[-1]) != (
                not visible[-1]
            ):
                raise ValueError("Group or sibling leakage")
            if not visible[-1]:
                hidden[key] = original[-1]
        if len(truth) != len(hidden) or dict(truth) != hidden:
            raise ValueError("Labels do not match masked rows")
        seen.update(groups)
        sizes[split] = len(keys)
        masked[split] = len(hidden)
    if sizes != profile["splits"] or masked != profile["masked"]:
        raise ValueError("Incorrect profile counts")
    return dict(seed=seed, splits=sizes, masked=masked)


def public_counts(report):
    result = {"seed": report["seed"]}
    for field in ("splits", "masked"):
        result[field] = {key: report[field][key] for key in SPLITS}
    if any(
        type(v) is not int or v < 0
        for v in [
            result["seed"],
            *result["splits"].values(),
            *result["masked"].values(),
        ]
    ):
        raise ValueError("Expected nonnegative sample counts")
    if any(result["masked"][key] > result["splits"][key] for key in SPLITS):
        raise ValueError("Impossible mask count")
    return result


def publish_all():
    from .salt import public_summary
    from .freeze import SEEDS, SOURCES_WITH_DATA, verify_frozen

    data = {
        str(seed): {
            src: public_counts(verify_frozen(src, seed)) for src in SOURCES_WITH_DATA
        }
        for seed in SEEDS
    }
    fixture = json.loads((HERE.parent / "starter/fixture.json").read_text())
    output = HERE.parent / "apps/web/src/research.local.json"
    output.write_text(
        json.dumps(
            dict(cohorts=data, fixture=len(fixture["payments"]), salt=public_summary()),
            indent=2,
        )
        + "\n"
    )
    print("Published aggregate counts for", len(data), "seeds")


def publish(seed):
    result = {}
    for src in ("olist", "rel-f1"):
        if (raw(src).parent / ("prepared-v1-" + str(seed))).exists():
            result[src] = audit(src, seed)
    fixture = json.loads((HERE.parent / "starter/fixture.json").read_text())
    output = HERE.parent / "apps/web/src/research.local.json"
    output.write_text(
        json.dumps(dict(samples=result, fixture=len(fixture["payments"])), indent=2)
        + "\n"
    )
    print("Published audited counts for", ", ".join(result) or "the fixture only")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--all-seeds", action="store_true")
    args = parser.parse_args()
    if args.all_seeds:
        publish_all()
    else:
        publish(args.seed)
