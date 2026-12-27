import csv
import json
import re
from typing import Literal
from .compatibility import assess, from_csv
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from .auth import operator
from .csv_data import inspect
from .reports import ReportError


class Upload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["auto", "rules", "hybrid"] = "auto"
    domain: Literal["receipts", "other", "unknown"] = "unknown"
    unit: str = Field(default="rupees", max_length=24)
    orders: str
    payments: str
    mapping: dict[str, dict[str, str]] = Field(default_factory=dict)
    name: str = Field(default="", max_length=60)


class Archive(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: UUID
    version_no: int = Field(strict=True, ge=0, le=2147483647)


def process(writer, raw, commit):
    try:
        data = Upload.model_validate_json(raw)
        report, clean = inspect(
            dict(orders=data.orders, payments=data.payments), data.mapping
        )
    except csv.Error:
        raise ReportError("Malformed CSV. Check quotes and delimiters.")
    except ValueError as e:
        raise ReportError(
            str(e)
            if type(e) is ValueError
            else "Check the two CSV files, dataset name and mapping."
        )
    if data.unit != "rupees":
        report["invalid"] += 1
        report["errors"].insert(
            0, "Convert both amount columns to INR rupees with at most two decimals."
        )
    profile = dict(
        schema={
            k: {
                field: info[field]
                for field in ("fields", "mapping", "columns", "types", "count")
            }
            for k, info in report["files"].items()
        },
        name=data.name,
        domain=data.domain,
        mode=data.mode,
        unit=data.unit,
    )
    report["compatibility"] = assess(profile, *from_csv(clean), errors=report["errors"])
    if not commit:
        return report
    if report["invalid"]:
        raise ReportError(report["errors"][0])
    if data.mode == "hybrid" and not report["compatibility"]["eligible"]:
        raise ReportError(
            "Hybrid requires an eligible model. Recheck compatibility or use Automatic."
        )
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.()-]{0,59}", data.name):
        raise ReportError("Use a short name starting with a letter or digit.")
    key = uuid4()
    with writer.begin() as db:
        db.execute(
            text(
                "SELECT public.import_csv(:id,:title,CAST(:orders AS jsonb),CAST(:payments AS jsonb))"
            ),
            dict(
                id=key, title=data.name, **{k: json.dumps(v) for k, v in clean.items()}
            ),
        )
        db.execute(
            text("INSERT INTO import_profile VALUES (:id, CAST(:profile AS jsonb))"),
            dict(id=key, profile=json.dumps(profile)),
        )
    return {"id": key}


def import_routes(writer):
    router = APIRouter(prefix="/api/v1", dependencies=[Depends(operator)])

    @router.post(
        "/imports",
        operation_id="importDataset",
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": Upload.model_json_schema()}},
            }
        },
    )
    async def upload(request: Request, commit: bool = False) -> dict:
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            raise ReportError("Expected a JSON envelope with two CSV strings.", 415)
        raw = bytearray()
        async for piece in request.stream():
            if len(raw) + len(piece) > 4_500_000:
                raise ReportError("Upload too large.", 413)
            raw.extend(piece)
        return await run_in_threadpool(process, writer, raw, commit)

    @router.post("/datasets/{dataset_id}/archive", operation_id="archiveDataset")
    def archive(dataset_id: UUID, request: Archive) -> dict:
        if request.confirm != dataset_id:
            raise ReportError("Confirm the selected dataset ID.")
        with writer.begin() as db:
            db.execute(
                text(
                    "SELECT pg_advisory_xact_lock(hashtextextended(CAST(:id AS text),13))"
                ),
                dict(id=dataset_id),
            )
            if not db.scalar(
                text("SELECT public.archive_csv(:id,:version)"),
                dict(id=dataset_id, version=request.version_no),
            ):
                raise ReportError(
                    "Only active CSV imports at their latest version with no pending trials can be archived.",
                    409,
                    "archive_conflict",
                )
        return {"archived": dataset_id}

    return router
