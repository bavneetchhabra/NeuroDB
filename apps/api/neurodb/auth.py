"""Local bearer credentials. The role and audit identity belong to the server."""

import os
import secrets
from dataclasses import dataclass
from fastapi import Depends
from fastapi.security import HTTPBearer

from .reports import ReportError


@dataclass(frozen=True)
class Identity:
    role: str
    actor: str


def require(role):
    bearer = HTTPBearer(scheme_name=role.title(), auto_error=False)

    def authorize(credentials=Depends(bearer)):
        tokens = {
            r: os.environ.get(r.upper() + "_TOKEN", "")
            for r in ("reviewer", "operator")
        }
        if not all(tokens.values()) or len(set(tokens.values())) != len(tokens):
            raise ReportError(
                "Configure distinct local credentials.", 503, "credentials_unavailable"
            )
        if credentials:
            for name, token in tokens.items():
                if secrets.compare_digest(
                    credentials.credentials.encode(), token.encode()
                ):
                    if name != role:
                        raise ReportError(
                            "This credential has the wrong role.", 403, "forbidden"
                        )
                    return Identity(name, "local-" + name)
        raise ReportError("Enter a valid local credential.", 401, "unauthorized")

    return authorize


reviewer = require("reviewer")
operator = require("operator")
