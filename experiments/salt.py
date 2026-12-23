"""Opt-in importer for an already authorized Hugging Face account or official local files."""

import argparse
import csv
import json
import os
import shutil
import tempfile
from collections import Counter
from datetime import datetime, date
from pathlib import Path

from .download import SOURCES, raw, digest, verify

INFO = SOURCES["salt"]
DOC = "I_SalesDocument_train.parquet"
ITEM = "I_SalesDocumentItem_train.parquet"
VERSION = "salt-documents-v1"


def fetch_authorized(local=None):
    folder = raw("salt")
    if set(INFO["files"]) != {DOC, ITEM}:
        raise ValueError("Unreviewed file set")
    missing = []
    for name, checksum in INFO["files"].items():
        if (folder / name).exists():
            verify(folder / name, checksum)
        else:
            missing.append(name)
    if not missing:
        return folder
    if local is None:
        try:
            from huggingface_hub import get_token, hf_hub_download, constants
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Install experiments/salt-requirements.txt in the research environment before signing in."
            ) from exc

        if constants.ENDPOINT.rstrip("/") != "https://huggingface.co":
            raise ValueError("Expected the official Hugging Face endpoint")
        if not get_token():
            raise PermissionError(
                "Publisher consent and a local Hugging Face login are required. No gated data requested."
            )
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        staging = Path(tmp)
        for name in missing:
            if local is not None:
                shutil.copyfile(local / name, staging / name)
            else:
                try:
                    hf_hub_download(
                        "SAP/SALT",
                        repo_type="dataset",
                        revision=INFO["version"],
                        filename=name,
                        token=True,
                        local_dir=staging,
                        cache_dir=staging / "cache",
                    )
                except Exception as exc:
                    status = getattr(
                        getattr(exc, "response", None), "status_code", None
                    )
                    if status in (401, 403):
                        raise PermissionError(
                            "Hugging Face denied access. Review the SAP SALT terms with your account."
                        ) from None
                    raise RuntimeError(
                        f"Publisher download failed ({type(exc).__name__}). Original data preserved."
                    ) from None
            verify(staging / name, INFO["files"][name])
        for name in missing:
            (staging / name).chmod(0o400)
            (folder / name).hardlink_to(staging / name)
    return folder


def calendar_day(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if len(text) in (8, 14) and text.isdigit():
        return datetime.strptime(
            text, "%Y%m%d" if len(text) == 8 else "%Y%m%d%H%M%S"
        ).date()
    return datetime.fromisoformat(text).date()


def columns(parquet, choices):
    names = {name.upper(): name for name in parquet.schema_arrow.names}
    result = []
    for alternatives in choices:
        key = next((x for x in alternatives if x in names), None)
        if not key:
            raise ValueError(
                "Unsupported normalized SALT schema. Review document, item and creation columns."
            )
        result.append(names[key])
    return result


def pairs(table, fields):
    for batch in table.iter_batches(batch_size=32768, columns=fields):
        yield from zip(
            batch.column(0).to_pylist(), batch.column(1).to_pylist(), strict=True
        )


def project(folder, dest):
    import pyarrow.parquet as pq

    docs = pq.ParquetFile(folder / DOC)
    items = pq.ParquetFile(folder / ITEM)
    doc_fields = columns(
        docs, [("SALESDOCUMENT",), ("CREATIONTIMESTAMP", "CREATIONDATE")]
    )
    item_fields = columns(items, [("SALESDOCUMENT",), ("SALESDOCUMENTITEM", "ID")])
    days = {}
    for doc, stamp in pairs(docs, doc_fields):
        if doc in (None, "") or doc in days:
            raise ValueError("Null or duplicate document")
        days[doc] = calendar_day(stamp)
    counts = Counter()
    seen = set()
    for doc, item in pairs(items, item_fields):
        if doc not in days or item in (None, "") or (doc, item) in seen:
            raise ValueError("Orphan, duplicate or missing item key")
        counts[doc] += 1
        seen.add((doc, item))
    ordered = sorted(days.values())
    if len(set(ordered)) < 5 or not seen:
        raise ValueError("Insufficient document history")
    cutoff = ordered[4 * len(ordered) // 5]
    first = ordered[0]
    totals = {}
    for part in ("train", "validation"):
        selected = [
            ((day - first).days, counts[doc])
            for doc, day in days.items()
            if (day < cutoff) == (part == "train")
        ]
        if not selected:
            raise ValueError("Chronological split is empty")
        totals[part] = len(selected)
        with (dest / (part + ".csv")).open("x", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(("day_offset", "items"))
            writer.writerows(selected)
    return dict(
        protocol=VERSION,
        revision=INFO["version"],
        license=INFO["license"],
        files=INFO["files"],
        columns=[doc_fields, item_fields],
        documents=len(days),
        items=len(seen),
        empty_documents=len(days) - len(counts),
        days=(cutoff - first).days,
        split=totals,
        cutoff=cutoff.isoformat(),
        outputs={p.name: digest(p) for p in dest.glob("*.csv")},
    )


def verified():
    folder = raw("salt")
    path = folder.parent / VERSION
    if not (path / "manifest.json").is_file():
        return None
    manifest = json.loads((path / "manifest.json").read_text())
    if (manifest["protocol"], manifest["revision"], manifest["files"]) != (
        VERSION,
        INFO["version"],
        INFO["files"],
    ):
        raise ValueError("SALT revision mismatch")
    for name, checksum in INFO["files"].items():
        verify(folder / name, checksum)
    if type(manifest["days"]) is not int or manifest["days"] < 1:
        raise ValueError("Invalid SALT cutoff")
    total_items = total_docs = empty = 0
    for part in ("train", "validation"):
        name = part + ".csv"
        verify(path / name, manifest["outputs"][name])
        with (path / name).open(newline="") as f:
            reader = csv.reader(f, strict=True)
            if next(reader, None) != ["day_offset", "items"]:
                raise ValueError("Unexpected SALT projection columns")
            rows = 0
            for day, items in reader:
                offset, count = int(day), int(items)
                if (
                    offset < 0
                    or count < 0
                    or (offset < manifest["days"]) != (part == "train")
                ):
                    raise ValueError("SALT chronology or item count mismatch")
                rows += 1
                total_items += count
                empty += count == 0
        if rows != manifest["split"][part] or rows <= 0:
            raise ValueError("Invalid SALT split size")
        total_docs += rows
    if (total_docs, total_items, empty) != (
        manifest["documents"],
        manifest["items"],
        manifest["empty_documents"],
    ):
        raise ValueError("SALT document or item totals changed")
    return manifest


def manifest_digest():
    return digest(raw("salt").parent / VERSION / "manifest.json")


def check_run(report):
    if any(r["source"] == "salt" for r in report["records"]):
        if report["inputs"].get(VERSION) != manifest_digest():
            raise ValueError("SALT manifest changed since training")


def public_summary():
    report = verified()
    if report is None:
        return None
    return dict(
        train=report["split"]["train"],
        validation=report["split"]["validation"],
        items=report["items"],
    )


def prepare(local=None):
    folder = fetch_authorized(local)
    destination = folder.parent / VERSION
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        dest = Path(tmp) / "projection"
        dest.mkdir()
        manifest = project(folder, dest)
        (dest / "manifest.json").write_text(
            json.dumps(manifest, sort_keys=True, indent=2)
        )
        if destination.exists():
            if verified() != manifest:
                raise ValueError("Existing SALT projection changed")
        else:
            dest.rename(destination)
    return verified()


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local", type=Path, help="Directory of publisher-authorized original files"
    )
    try:
        result = prepare(parser.parse_args().local)
        print("Verified SALT training release", result["split"])
    except (PermissionError, ValueError, RuntimeError, FileNotFoundError) as exc:
        raise SystemExit(str(exc)) from None
