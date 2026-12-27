from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

from .auth import operator
from .metrics import VARIANTS, decide, summarize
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
                "SELECT * FROM bench_job WHERE id=:id AND NOT EXISTS (SELECT FROM report_run r JOIN import_archive a USING(dataset_id) WHERE r.id=bench_job.run_id)"
                + (" FOR UPDATE" if lock else "")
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
            db.execute(
                text(
                    "SELECT pg_advisory_xact_lock(hashtextextended(dataset_id::text, 13)) FROM report_run WHERE id=:id"
                ),
                dict(id=run_id),
            )
            template = db.scalar(
                text(
                    "SELECT template FROM report_run WHERE id=:id AND NOT EXISTS(SELECT FROM import_archive a WHERE a.dataset_id=report_run.dataset_id)"
                ),
                dict(id=run_id),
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

    @router.get("/benchmarks/history", operation_id="historicalTrials")
    def history() -> list[dict]:
        with engine.connect() as db:
            rows = db.execute(
                text("""
                SELECT id,created_at,metrics,variant,template FROM (
                 SELECT j.id,j.created_at,j.metrics,j.variant,r.template,
                    row_number() OVER (PARTITION BY r.template ORDER BY j.created_at DESC,j.id) AS seq
                 FROM bench_job j JOIN report_run r ON r.id=j.run_id
                 JOIN dataset d ON d.id=r.dataset_id
                 WHERE j.state='complete' AND d.generator_version='scale-v1'
                 AND j.metrics->>'generator'='scale-v1' AND j.metrics ? 'query'
                ) ranked WHERE seq<=3 ORDER BY seq,template
            """)
            ).mappings()
            output = []
            for row in rows:
                m = row["metrics"]
                summary = decide(m)
                if summary["decision"] not in ("keep baseline", "consider") or summary[
                    "decision"
                ] != m.get("decision"):
                    continue
                if any(
                    summarize(m[k]["pairs"]) != m[k]
                    for k in ("reads", "placebo", "writes")
                ):
                    continue
                if row["variant"] != VARIANTS[row["template"]] or not m.get("plans"):
                    continue
                output.append(dict(row, metrics={**m, **summary}))
            return output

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
