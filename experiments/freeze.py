"""Rebuild pinned inputs in scratch, verify existing layers and freeze immutable v2 projections."""

import argparse
import csv
import json
import os
import tempfile
from pathlib import Path

from apps.api.neurodb.synthetic import OFFLINE_VERSION as VERSION
from .cohorts import check_edges, profile, shared, synthetic, write
from .dashboard import SPLITS, audit
from .download import BASE, SOURCES, digest, fetch, raw, verify
from .prepare import prepare
from .projections import eligible

SEEDS = (42, 73, 101)
SOURCES_WITH_DATA = ("olist", "rel-f1", "synthetic")
PROTOCOL = "cohort-v2"


def files(folder):
    return {
        str(p.relative_to(folder)): digest(p)
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def location(source, seed):
    parent = (
        BASE / "synthetic" / VERSION if source == "synthetic" else raw(source).parent
    )
    return parent / f"{PROTOCOL}-{seed}"


def prepared(source, seed):
    return raw(source).parent / f"prepared-v1-{seed}"


def replay(source, seed):
    path = prepared(source, seed)
    if not path.exists():
        prepare(source, seed)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        prepare(source, seed, replay_root=Path(tmp))
        checks = files(Path(tmp) / path.name)
        if files(path) != checks:
            raise ValueError("Prepared files do not match the pinned raw release")
    return checks


def real(root, source, seed):
    checks = replay(source, seed)
    path = prepared(source, seed)
    summary = audit(source, seed)
    origin = json.loads((path / "profile.json").read_text())
    summary.update(
        source=source,
        version=SOURCES[source]["version"],
        counts=origin["counts"],
        input_hashes=checks,
        profiles={},
        shared={},
        mask_rates_pct={},
    )
    for i, part in enumerate(SPLITS):
        with (path / "observed" / (part + ".csv")).open(newline="") as f:
            records = list(csv.reader(f))[1:]
        if source == "olist":
            rows = [
                dict(event=k, day=day, amount=int(amount), method=method, link=order)
                for k, day, amount, method, order in records
            ]
            summary["shared"][part] = shared(rows, seed * 100 + i, root, part)
            # Purchase day is derived through the hidden order. No day or order ID in the feature file.
            inputs = [
                dict(event=r["event"], amount=r["amount"], method=r["method"])
                for r in rows
            ]
        else:
            rows = [
                dict(event=k, day=day, race=race, driver=driver, link=team)
                for k, day, race, driver, team in records
            ]
            inputs = rows
        check_edges(rows)
        summary["profiles"][part] = profile(rows)
        summary["mask_rates_pct"][part] = 100 * summary["masked"][part] / len(rows)
        # Keep join keys stable across partitions for strictly historical graph construction.
        write(root / "observed" / (part + ".csv"), inputs)
    return summary


def build(root, source, seed):
    if source not in SOURCES_WITH_DATA:
        raise ValueError("Source unavailable")
    report = (
        synthetic(root, seed) if source == "synthetic" else real(root, source, seed)
    )
    report.update(
        protocol=PROTOCOL,
        tasks=[
            t
            for t in ("shared_amount", "receipt_link", "historical_constructor", "sql")
            if eligible(source, t)
        ],
        provenance=SOURCES.get(
            source,
            {
                "version": VERSION,
                "source": "neurodb.synthetic",
                "license": "local synthetic",
            },
        ),
        changes="Time split, seeded whole-group masks and separate observed copies. Shared amount stress multiplies 1% by ten where eligible.",
    )
    profiles = report["profiles"]
    for before, after in zip(SPLITS, SPLITS[1:]):
        if profiles[before]["last"] > profiles[after]["first"]:
            raise ValueError("Date overlap")
    report["missing_rate_delta"] = {
        s: report["masked"][s] / report["splits"][s]
        - report["masked"]["train"] / report["splits"]["train"]
        for s in SPLITS[1:]
    }
    report["files"] = files(root)
    (root / "manifest.json").write_text(
        json.dumps(report, sort_keys=True, indent=2) + "\n"
    )
    return report


def verify_frozen(source, seed, *, training=False):
    path = location(source, seed)
    report = json.loads((path / "manifest.json").read_text())
    actual = files(path)
    actual.pop("manifest.json")
    if report["files"] != actual or (
        report["protocol"],
        report["source"],
        report["seed"],
    ) != (PROTOCOL, source, seed):
        raise ValueError("Altered frozen projection")
    if training:
        # Integrity checks can hash sealed bytes without decoding any test labels.
        if source != "synthetic":
            for name, checksum in SOURCES[source]["files"].items():
                verify(raw(source) / name, checksum)
            if report["input_hashes"] != files(prepared(source, seed)):
                raise ValueError("Changed frozen source")
        return report
    if source != "synthetic":
        counts = audit(source, seed)
        if report["input_hashes"] != files(prepared(source, seed)) or any(
            report[k] != v for k, v in counts.items()
        ):
            raise ValueError("Changed input or inconsistent aggregate")
    if source == "synthetic":
        for part in SPLITS:
            with (path / "observed" / (part + ".csv")).open(newline="") as f:
                rows = list(csv.DictReader(f))
            if (
                len(rows) != report["splits"][part]
                or sum(not r["link"] for r in rows) != report["masked"][part]
            ):
                raise ValueError("Inconsistent synthetic aggregate")
    return report


def freeze(source, seed):
    if source not in SOURCES_WITH_DATA:
        raise ValueError("Source unavailable")
    path = location(source, seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        root = Path(tmp) / "cohort"
        root.mkdir()
        build(root, source, seed)
        if path.exists():
            if files(root) != files(path):
                raise ValueError("Frozen cohort differs from deterministic replay")
        else:
            for f in root.rglob("*"):
                if f.is_file():
                    f.chmod(0o400)
            root.rename(path)
            if source == "synthetic":
                root.mkdir()
                build(root, source, seed)
                if files(root) != files(path):
                    raise ValueError("Synthetic replay failed")
    return verify_frozen(source, seed)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=SOURCES_WITH_DATA)
    args = parser.parse_args()
    for src in ([args.source] if args.source else SOURCES_WITH_DATA):
        if src != "synthetic":
            fetch(src)
        for seed in SEEDS:
            result = freeze(src, seed)
            print(src, seed, result["splits"], result["masked"], flush=True)
