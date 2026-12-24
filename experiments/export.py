"""S09 reproducible public bundle, rebuilt and audited without opening source labels."""

import csv
import io
import json
from pathlib import Path

from .evaluate import ROOT
from .graph_inputs import WEB, checked_id
from .publish import atomic
from .report_html import render
from .results import aggregate


def encode(value):
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, indent=2) + "\n"
    ).encode()


def measurements(report):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    header = Path(__file__).parents[1] / "contracts/experiments.csv"
    writer.writerow(header.read_text().splitlines()[0].split(","))

    def record(
        dataset,
        seed,
        part,
        variant,
        version,
        n,
        cases,
        key,
        value,
        unit,
        excluded=0,
        reason="",
    ):
        if value is None:
            return
        writer.writerow(
            [
                report["id"],
                report["recorded_utc"],
                report["commit"],
                dataset,
                seed,
                part,
                variant,
                version,
                report["hardware"],
                n,
                cases,
                key,
                value,
                unit,
                excluded,
                reason,
                "evidence.json",
            ]
        )

    for entry in report["policies"]:
        for key, value in entry.items():
            if key in ("policy", "cases", "budget"):
                continue
            unit = (
                "ms"
                if key == "elapsed_ms"
                else "checks" if key.startswith("checks") else "fraction"
            )
            record(
                "blind",
                "all",
                "test",
                entry["policy"] + "-" + str(entry["budget"]),
                report["selection"]["id"],
                0,
                entry["cases"],
                key,
                value,
                unit,
                report["cases"]["excluded"],
                "infeasible",
            )
    for key, value in report["cases"].items():
        record(
            "blind",
            "all",
            "test",
            "eligibility",
            "evidence-v1",
            0,
            report["fresh"] + report["frozen"],
            key,
            value,
            "cases",
        )
    for r in report["records"]:
        task = r["task"]
        prefix = (r["source"], r["seed"], "reserved" if task == "runtime" else "test")
        for model, stats in r["scores"].items():
            version = report["selection"]["id" if model == "graph" else "s07"]
            for key, value in stats.items():
                if isinstance(value, dict):
                    continue
                unit = "fraction"
                if key in (
                    "budget",
                    "tp",
                    "fp",
                    "tn",
                    "fn",
                    "n",
                    "extra_hits",
                    "false_positives",
                ):
                    unit = "rows"
                elif key == "mae_ms":
                    unit = "ms"
                elif key == "q_error":
                    unit = "ratio"
                elif key == "threshold":
                    unit = "score"
                record(
                    *prefix, task + "-" + model, version, r["n"], 0, key, value, unit
                )
        for t in r.get("trials", []):
            for field, unit in [
                ("median_ms", "ms"),
                ("gain_pct", "percent"),
                ("write_loss_pct", "percent"),
                ("index_bytes", "bytes"),
            ]:
                if field != "median_ms" and t["variant"] == "baseline":
                    continue
                record(
                    *prefix,
                    t["group"] + "-" + t["variant"],
                    "PostgreSQL",
                    1,
                    0,
                    field,
                    t[field],
                    unit
                )
    for w in report["evidence"]["worlds"]:
        record(
            "illustration",
            "870002",
            "demo",
            "witness",
            "proof-1",
            0,
            1,
            "total_paise",
            w["total_paise"],
            "INR paise",
        )
    return stream.getvalue().encode()


def bundle(root):
    report = aggregate(root)
    summary = {
        key: report[key]
        for key in (
            "schema",
            "id",
            "cases",
            "fresh",
            "frozen",
            "policies",
            "comparison",
            "evidence",
            "selection",
        )
    }
    return encode(summary), {
        "index.html": render(report).encode(),
        "evidence.json": encode(report),
        "measurements.csv": measurements(report),
    }


def latest():
    return ROOT / "runs" / checked_id((ROOT / "latest").read_text().strip())


def publish():
    root = latest()
    summary, files = bundle(root)
    for folder in (root / "report", WEB.parent / "public/evidence" / root.name):
        folder.mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            atomic(folder / name, content)
    atomic(WEB / "evidence.local.json", summary)
    print("Published", root / "report/index.html")


def verify_files(folder, expected):
    if {str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()} != set(
        expected
    ):
        raise ValueError("Missing or unexpected evidence file")
    for name, content in expected.items():
        path = folder / name
        if path.is_symlink() or path.read_bytes() != content:
            raise ValueError("Evidence differs from logs: " + name)


def audit_exports(web):
    public = web / "src/evidence.local.json"
    if not public.exists():
        if any((web / "dist/evidence").rglob("*")):
            raise ValueError("Orphaned report")
        return set()
    root = latest()
    summary, files = bundle(root)
    if public.read_bytes() != summary:
        raise ValueError("Dashboard differs from S09 logs")
    verify_files(root / "report", files)
    for base in ("public", "dist"):
        verify_files(
            web / base / "evidence", {root.name + "/" + k: v for k, v in files.items()}
        )
    print("Verified held-out dashboard, decisions, HTML, JSON and CSV", root.name)
    return {web / "dist/evidence" / root.name / "measurements.csv"}


if __name__ == "__main__":
    publish()
