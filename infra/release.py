"""Build a local source archive from a committed tree. Never include working files."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import stat
import subprocess
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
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
SOURCE = {
    ".py",
    ".md",
    ".sql",
    ".sh",
    ".yml",
    ".yaml",
    ".ini",
    ".css",
    ".tsx",
    ".ts",
    ".js",
    ".mjs",
    ".txt",
    ".lock",
}
SPECIAL = {
    ".gitignore",
    ".env.example",
    "Makefile",
    "apps/api/Dockerfile",
    "apps/web/index.html",
    "contracts/experiments.csv",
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


def check(path, payload):
    p = Path(path)
    if (
        p.is_absolute()
        or ".." in p.parts
        or PRIVATE.intersection(p.parts)
        or any(part.startswith(".env") and part != ".env.example" for part in p.parts)
    ):
        raise ValueError("Private or invalid path " + path)
    if path not in ALLOW_JSON | SPECIAL and p.suffix not in SOURCE:
        raise ValueError("Unreviewed file " + path)
    text = payload.decode("utf-8")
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
                check(name, z.read(entry))
            checked.add(name)
    if not ALLOW_JSON | SPECIAL <= checked:
        raise ValueError("Incomplete release")
    output = ROOT / "artifacts/s10"
    output.mkdir(parents=True, exist_ok=True)
    path = output / f"NeuroDB-{commit[:8]}-source.zip"
    path.write_bytes(archive)
    checksum = sha256(archive).hexdigest()
    path.with_suffix(".sha256").write_text(f"{checksum}  {path.name}\n")
    print("Checked", len(checked), "files", checksum, path)


if __name__ == "__main__":
    build()
