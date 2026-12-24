"""Verify public counts, web isolation, frozen inputs and actual lab measurements."""

import csv
import json
import re
from pathlib import Path

from .dashboard import public_counts
from .download import HERE, digest
from .freeze import SEEDS, SOURCES_WITH_DATA, location, verify_frozen
from .measure import LOG, validate


def audit_bundle(web, profiles):
    published = json.loads((web / "src/research.local.json").read_text())
    fixture = json.loads((HERE.parent / "starter/fixture.json").read_text())
    from .salt import check_run, public_summary

    expected = {"cohorts": profiles, "fixture": len(fixture["payments"])}
    salt = public_summary()
    if "salt" in published or salt is not None:
        expected["salt"] = salt
    if published != expected:
        raise ValueError("Unexpected public data")
    local = web / "src/models.local.json"
    if local.exists():
        from .publish import RUNS, redact
        from .real_runtime import training_table

        public = json.loads(local.read_text())
        if not re.fullmatch(r"\d{8}T\d{6}Z-[a-f0-9]{8}", public["id"]):
            raise ValueError("Invalid run ID")
        run = RUNS / public["id"]
        metrics = json.loads((run / "metrics-v1.json").read_text())
        check_run(metrics)
        if public != {
            "schema": "baselines-v1",
            "id": metrics["id"],
            "records": [redact(row) for row in metrics["records"]],
        }:
            raise ValueError("Published validation scores do not match run logs")
        for row in metrics["records"]:
            if (
                row["task"] == "runtime"
                and row["source"] != "synthetic"
                and row["state"] == "complete"
            ):
                source = row["source"]
                folder = run / f'runtime-{source}-{row["seed"]}'
                table = json.loads((folder / "runtime-table.json").read_text())
                if table != training_table(source):
                    raise ValueError(
                        "Real source timing table does not match lab evidence"
                    )
                for name, checksum in row["artifacts"].items():
                    if Path(name).name != name or digest(folder / name) != checksum:
                        raise ValueError("Changed real runtime artifact")
                from .validation import regression

                predictions = json.loads(
                    (folder / "validation-predictions.json").read_text()
                )
                actual = [r["median_ms"] for r in table if r["split"] == "validation"]
                if actual != [p["median_ms"] for p in predictions]:
                    raise ValueError("Measured validation targets changed")
                for model, column in [
                    ("median", "template_ms"),
                    ("cost", "cost_ms"),
                    ("xgboost", "xgboost_ms"),
                ]:
                    if (
                        regression(actual, [p[column] for p in predictions])
                        != row["scores"][model]
                    ):
                        raise ValueError(
                            "Published runtime error does not match predictions"
                        )
                print("Verified real runtime predictions", source, len(predictions))
        graph = web / "src/graph.local.json"
        if graph.exists():
            from .graph_report import audit

            if json.loads(graph.read_text()).get("s07") == public["id"]:
                audit()
            else:
                print("S08 comparison pending for new S07 inputs")
    from .export import audit_exports

    allowed_csv = audit_exports(web)
    dist = web / "dist"
    files = [p for p in dist.rglob("*") if p.is_file()]
    if not files or not (dist / "index.html").exists():
        raise ValueError("Build the dashboard first")
    forbidden = (
        "private_truth",
        "validation-logits.json",
        "weights.pt",
        "candidates.json",
        "shared_observed",
        "prepared-v1-",
        "cohort-v2-",
        "payment_sequential",
        "order_purchase_timestamp",
        "resultId,",
        "constructor_id",
        "driver_id",
        "day_offset,items",
        "salt-documents-v1",
        "SALESDOCUMENTITEM",
        "CREATIONDATE",
    )
    text = "\n".join(
        p.read_text() for p in files if p.suffix in (".html", ".js", ".css", ".json")
    )
    if any(
        p.suffix in (".csv", ".parquet", ".jsonl", ".zip") and p not in allowed_csv
        for p in files
    ) or any(k in text for k in forbidden):
        raise ValueError("Research records or private paths in the web bundle")
    # Detect accidental inclusion of any observed opaque synthetic key, including in minified JS.
    ids = set(re.findall(r"(?<![a-f0-9])[a-f0-9]{24}(?![a-f0-9])", text))
    for seed in SEEDS:
        for file in (location("synthetic", seed) / "observed").glob("*.csv"):
            with file.open(newline="") as f:
                for row in csv.reader(f):
                    if ids.intersection(row):
                        raise ValueError("Research identifier leaked")


def audit_logs():
    counts = {}
    inputs = {}
    for seed in SEEDS:
        counts[str(seed)] = {}
        for src in SOURCES_WITH_DATA:
            report = verify_frozen(src, seed)
            counts[str(seed)][src] = public_counts(report)
            inputs[src, seed] = report
    audit_bundle(HERE.parent / "apps/web", counts)
    complete = set()
    entries = []
    for file in sorted(LOG.glob("*.json")):
        record = json.loads(file.read_text())
        if record.get("state") != "complete":
            print("Retained failure", file.name, record.get("error"))
            continue
        src, seed = record["source"], record["seed"]
        manifest = inputs[src, seed]
        validate(record, src, seed, manifest["splits"]["train"])
        if (
            record["source_revision"] != manifest["version"]
            or record["input_hash"]
            != digest(location(src, seed) / "observed/train.csv")
            or record["id"] != file.stem
            or record["workload_group"] != src + "-v1-train"
        ):
            raise ValueError("Unlinked trial")
        complete.add((src, seed))
        for side in "ab":
            for metric in ["median_ms", "p95_ms"]:
                entries.append(
                    dict(
                        experiment_id=record["id"],
                        recorded_utc=record["recorded_utc"],
                        dataset=src,
                        seed=seed,
                        split="train",
                        variant="baseline" if side == "a" else record["variant"],
                        hardware=record["machine"],
                        rows=record["rows"],
                        metric=metric,
                        value=record["reads"][side][metric],
                        unit="ms",
                        reason=record["decision"],
                        artifact_path=str(file.relative_to(HERE.parent)),
                    )
                )
    if complete != {(s, i) for s in ("olist", "rel-f1") for i in SEEDS}:
        raise ValueError("A real trial is missing")
    header = (
        (HERE.parent / "contracts/experiments.csv")
        .read_text()
        .splitlines()[0]
        .split(",")
    )
    with (LOG.parent / "experiments.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=header)
        writer.writeheader()
        writer.writerows(entries)
    print(
        "Verified public counts, browser isolation and",
        len(complete),
        "source/seed trials",
    )


if __name__ == "__main__":
    audit_logs()
