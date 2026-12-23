"""Generate missing local credentials without rotating existing database passwords."""

import os
import secrets
from pathlib import Path

path = Path(".env")
os.umask(0o077)
current = path.read_text() if path.exists() else ""
keys = {line.split("=", 1)[0].strip() for line in current.splitlines() if "=" in line}
with path.open("a") as file:
    if current and not current.endswith("\n"):
        print(file=file)
    for key in (
        "POSTGRES_PASSWORD",
        "MIGRATE_PASSWORD",
        "SEED_PASSWORD",
        "APP_PASSWORD",
        "REVIEW_PASSWORD",
        "REVIEWER_TOKEN",
        "OPERATOR_TOKEN",
        "WORKER_PASSWORD",
        "LAB_ADMIN_PASSWORD",
        "LAB_DDL_PASSWORD",
        "LAB_READ_PASSWORD",
        "LAB_MARKER",
    ):
        if key not in keys:
            print(f"{key}={secrets.token_hex(32)}", file=file)
path.chmod(0o600)
