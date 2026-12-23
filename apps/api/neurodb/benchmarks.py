from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

from .auth import operator
from .metrics import VARIANTS
from .reports import ReportError

WORKER_LOCK = 620051
Variant = Literal["idx_capture_time", "idx_merchant_time"]


class StartJob(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variant: Variant


class Job(BaseModel):
    id: UUID
    run_id: UUID
    variant: Variant
    state: Literal["queued", "running", "complete", "failed", "cancelled"]
    metrics: dict


def lookup(db, key, lock=False):
    row = (
        db.execute(
            text(
                "SELECT * FROM bench_job WHERE id=:id" + (" FOR UPDATE" if lock else "")
            ),
            dict(id=key),
        )
        .mappings()
        .first()
    )
    if not row:
        raise ReportError("Benchmark not found.", 404, "not_found")
    return Job(
        **{
            **row,
            "metrics": {
                **(row["metrics"] or {}),
                "cancel_requested": row["cancel_requested"],
            },
        }
    )


def benchmark_routes(engine):
    router = APIRouter(prefix="/api/v1")

    @router.post(
        "/runs/{run_id}/benchmarks",
        operation_id="startJob",
        status_code=202,
        dependencies=[Depends(operator)],
    )
    def start(run_id: UUID, request: StartJob) -> Job:
        with engine.begin() as db:
            template = db.scalar(
                text("SELECT template FROM report_run WHERE id=:id"), dict(id=run_id)
            )
            if not template:
                raise ReportError("Report not found.", 404, "not_found")
            if VARIANTS[template] != request.variant:
                raise ReportError(
                    "Choose the fixed index for this report.", 422, "invalid_variant"
                )
            if not db.scalar(
                text(
                    """SELECT EXISTS (SELECT FROM pg_locks
                WHERE locktype='advisory' AND database=(SELECT oid FROM pg_database WHERE datname=current_database())
                AND classid=0 AND objid=:key AND objsubid=1 AND granted)"""
                ),
                dict(key=WORKER_LOCK),
            ):
                raise ReportError(
                    "Start the local benchmark worker.", 503, "worker_unavailable"
                )
            key = uuid4()
            db.execute(
                text(
                    "INSERT INTO bench_job(id,run_id,variant,state) VALUES (:id,:run,:variant,'queued')"
                ),
                dict(id=key, run=run_id, variant=request.variant),
            )
            return lookup(db, key)

    @router.get("/benchmarks/{job_id}", operation_id="getJob")
    def get(job_id: UUID) -> Job:
        with engine.connect() as db:
            return lookup(db, job_id)

    @router.post(
        "/benchmarks/{job_id}/cancel",
        operation_id="cancelJob",
        dependencies=[Depends(operator)],
    )
    def cancel(job_id: UUID) -> Job:
        with engine.begin() as db:
            job = lookup(db, job_id, True)
            if job.state not in ("queued", "running"):
                raise ReportError("This benchmark has ended.", 409, "finished")
            db.execute(
                text("UPDATE bench_job SET cancel_requested=true WHERE id=:id"),
                dict(id=job_id),
            )
            return lookup(db, job_id)

    return router
