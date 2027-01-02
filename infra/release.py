"""Build a local source archive from a committed tree. Never include working files."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import stat
import subprocess
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
# Only the two visually reviewed synthetic fixtures may ship as images.
SCREENSHOTS = {
    "docs/images/receipt-challenge.jpg": "6c4b8c01fdbc200f122a2e287ca0bb49345aa6ddbbaaf1d905e1425d3e356b69",
    "docs/images/city-report.jpg": "40b2d6cbf2e812d74b64647edf56c0a21342ec6105318bbef7d43c7ac1e2ba05",
}
ALLOW_JSON = {
    "contracts/golden.json",
    "contracts/openapi.json",
    "experiments/sources.json",
    "apps/web/package-lock.json",
    "apps/web/package.json",
    "apps/web/tsconfig.json",
    "apps/api/neurodb/demo_receipts.json",
    "starter/fixture.json",
}
# Match source types to their intended directories. A suffix alone would allow
# a database dump or a generated report to enter the source package.
SOURCE = {
    "tests": {".py"},
    "infra": {".sh", ".py"},
    "starter": {".py"},
    "experiments": {".py"},
    "apps/api": {".py"},
    "apps/api/neurodb": {".py"},
    "apps/api/migrations": {".py"},
    "apps/api/migrations/versions": {".py", ".sql"},
    "apps/web": {".mjs"},
    "apps/web/src": {".ts", ".tsx", ".css"},
}
SPECIAL = {
    ".gitignore",
    ".env.example",
    "Makefile",
    "compose.yaml",
    ".github/workflows/foundation.yml",
    "README.md",
    "docs/architecture.md",
    "docs/datasets.md",
    "docs/evaluation.md",
    "docs/guide.md",
    "docs/related-work.md",
    "docs/reproduction.md",
    "docs/validation.md",
    "apps/api/Dockerfile",
    "apps/api/alembic.ini",
    "apps/api/requirements.lock",
    "apps/web/index.html",
    "apps/web/public/Schibsted-Grotesk-LICENSE.txt",
    "apps/web/vite.config.js",
    "contracts/experiments.csv",
    "contracts/analysis.sql",
    "contracts/queries.sql",
    "contracts/research.sql",
    "contracts/schema.sql",
    "experiments/requirements.txt",
    "experiments/graph-requirements.txt",
    "experiments/salt-requirements.txt",
    "experiments/report.css",
}
# These offline modules are not needed to boot the classroom application.
# Verify that the scoring and reporting stages also ship in a clean release.
EVIDENCE_MODULES = {
    "experiments/__init__.py",
    "experiments/blind.py",
    "experiments/evaluate.py",
    "experiments/evidence.py",
    "experiments/export.py",
    "experiments/heldout.py",
    "experiments/report_html.py",
    "experiments/results.py",
}
PRIVATE = {
    ".env",
    "private_truth",
    "artifacts",
    "node_modules",
    "data",
    "datasets",
    "dist",
    "runs",
    "__pycache__",
    ".venv",
    ".venv-research",
}


def local_secrets(env):
    """Read only this project's local credential values. Never log them."""
    if not env.is_file():
        return ()
    values = []
    for line in env.read_text().splitlines():
        name, _, value = line.partition("=")
        if name.strip().endswith(("_TOKEN", "_PASSWORD", "LAB_MARKER")):
            value = value.strip().strip(chr(34) + chr(39))
            if len(value) >= 8:
                values.append(value.encode())
    return tuple(values)


def check(path, payload, secrets=()):
    p = Path(path)
    if (
        p.is_absolute()
        or "\\" in path
        or p.as_posix() != path
        or ".." in p.parts
        or PRIVATE.intersection(p.parts)
        or any(part.startswith(".env") and part != ".env.example" for part in p.parts)
    ):
        raise ValueError("Private or invalid path " + path)
    if path in SCREENSHOTS:
        if sha256(payload).hexdigest() != SCREENSHOTS[path]:
            raise ValueError("Unreviewed screenshot " + path)
        return
    if path not in ALLOW_JSON | SPECIAL and p.suffix not in SOURCE.get(
        p.parent.as_posix(), set()
    ):
        raise ValueError("Unreviewed file " + path)
    if any(value in payload for value in secrets):
        raise ValueError("Local credential in " + path)
    text = payload.decode("utf-8")
    if "\x00" in text or re.search(
        r"(?im)^\\?COPY\s+[^;]+?\s+FROM\s+stdin;|^-- PostgreSQL database dump", text
    ):
        raise ValueError("Unexpected binary or database export in " + path)
    if re.search(
        r"(?im)^\s*(?:order_id,payment_sequential,|event,kind,link,amount|row_id,constructor_id|event,merchant,reference,amount,link,day,minute)",
        text,
    ):
        raise ValueError("Research rows or labels in " + path)
    if path == "contracts/experiments.csv" and len(text.splitlines()) != 1:
        raise ValueError("Generated results in contract")
    if path == ".env.example" and any(
        "=" in line and line.split("=", 1)[1].strip()
        for line in text.splitlines()
        if not line.strip().startswith("#")
    ):
        raise ValueError("Populated environment example")
    if re.search(
        r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|(?:ghp_|hf_)[a-zA-Z0-9]{25,}|github_pat_[a-zA-Z0-9_]{40,}|(?im:^\s*\w*(?:TOKEN|PASSWORD|LAB_MARKER)\s*=\s*['\"]?[A-Za-z0-9_-]{24,})",
        text,
    ):
        raise ValueError("Potential credential in " + path)


def build():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT)

    if git("status", "--porcelain"):
        raise ValueError("Commit or review pending changes before packaging")
    commit = git("rev-parse", "HEAD").decode().strip()
    archive = git("archive", "--format=zip", "--prefix=NeuroDB/", commit)
    # Preserve the input revision for an evaluation from an extracted ZIP.
    buf = BytesIO(archive)
    with ZipFile(buf, "a") as z:
        marker = ZipInfo("NeuroDB/REVISION", date_time=z.infolist()[0].date_time)
        marker.external_attr = 0o100644 << 16
        z.writestr(marker, commit + "\n")
    archive = buf.getvalue()
    secrets = local_secrets(ROOT / ".env")
    checked = set()
    with ZipFile(BytesIO(archive)) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            name = entry.filename.removeprefix("NeuroDB/")
            if stat.S_ISLNK(entry.external_attr >> 16) or name in checked:
                raise ValueError("Unexpected alias " + name)
            if name == "REVISION":
                if z.read(entry) != (commit + "\n").encode():
                    raise ValueError("Invalid source revision")
            else:
                check(name, z.read(entry), secrets)
            checked.add(name)
    missing = (ALLOW_JSON | SPECIAL | EVIDENCE_MODULES | set(SCREENSHOTS)) - checked
    if missing:
        raise ValueError("Incomplete release, missing " + ", ".join(sorted(missing)))
    output = ROOT / "artifacts/s10"
    output.mkdir(parents=True, exist_ok=True)
    path = output / f"NeuroDB-{commit[:8]}-source.zip"
    path.write_bytes(archive)
    checksum = sha256(archive).hexdigest()
    path.with_suffix(".sha256").write_text(f"{checksum}  {path.name}\n")
    print("Checked", len(checked), "files", checksum, path)


if __name__ == "__main__":
    build()
