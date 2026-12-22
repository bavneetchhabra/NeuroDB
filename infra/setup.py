import os
import secrets
from pathlib import Path

path = Path(".env")
if not path.exists():
    os.umask(0o077)
    with path.open("x") as file:
        for role in ("POSTGRES", "MIGRATE", "SEED", "APP"):
            print(f"{role}_PASSWORD={secrets.token_hex(32)}", file=file)
