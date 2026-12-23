"""Fetch only pinned non-commercial research inputs, never a user-supplied URL."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = json.loads((HERE / "sources.json").read_text())
BASE = HERE.parent / "artifacts" / "datasets"


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def verify(path, expected):
    if digest(path) != expected:
        raise ValueError(
            f"Unverified bytes for {path.name}. Check the publisher revision."
        )


def raw(name):
    return BASE / name / SOURCES[name]["version"] / "raw"


def fetch(name):
    info = SOURCES[name]
    if info.get("gated"):
        raise SystemExit(
            "SALT requires authorized access at "
            + info["source"]
            + ". No data downloaded."
        )
    folder = raw(name)
    folder.mkdir(parents=True, exist_ok=True)
    for filename, checksum in info["files"].items():
        out = folder / filename
        if not out.exists():
            url = (
                "https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce?datasetVersionNumber="
                + info["version"]
                if name == "olist"
                else "https://huggingface.co/datasets/stanford-star/relbench-v1/resolve/"
                + info["version"]
                + "/rel-f1/db/"
                + filename
            )
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                path = Path(tmp) / filename
                subprocess.run(
                    [
                        "curl",
                        "--proto",
                        "=https",
                        "--proto-redir",
                        "=https",
                        "-fsSL",
                        "--retry",
                        "2",
                        "--retry-all-errors",
                        "--max-time",
                        "90",
                        "--max-filesize",
                        "100000000",
                        "-o",
                        str(path),
                        url,
                    ],
                    check=True,
                )
                verify(path, checksum)
                path.chmod(0o400)
                out.hardlink_to(path)
        verify(out, checksum)
        print(name, filename, "verified", out.stat().st_size, "bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=SOURCES)
    fetch(parser.parse_args().source)
