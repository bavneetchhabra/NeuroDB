"""A single durable job queue. The session lock also advertises worker readiness."""

import json
from time import sleep

import psycopg
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool
from .benchmarks import WORKER_LOCK
from .db import database
from .lab import LabError, benchmark
from .reports import NewRun


def register(queue):
    if not queue.scalar(
        text("SELECT pg_try_advisory_lock(:key)"), dict(key=WORKER_LOCK)
    ):
        return False
    queue.execute(
        text(
            """UPDATE bench_job SET state='failed',
        metrics=coalesce(metrics,'{}') || '{"error":"worker_interrupted","decision":"inconclusive"}'::jsonb
        WHERE state='running'"""
        )
    )
    return True


def process(engine, queue):
    job = (
        queue.execute(
            text(
                """UPDATE bench_job SET state='running'
        WHERE id=(SELECT id FROM bench_job WHERE state='queued' ORDER BY created_at,id LIMIT 1 FOR UPDATE SKIP LOCKED)
        RETURNING id,run_id,variant"""
            )
        )
        .mappings()
        .first()
    )
    if not job:
        return False
    key = job["id"]
    metrics = {}

    def tick(phase, completed):
        if queue.invalidated:
            raise LabError("worker_interrupted")
        metrics.update(phase=phase, completed=completed)
        cancel = queue.scalar(
            text(
                """UPDATE bench_job SET metrics=CAST(:progress AS jsonb)
            WHERE id=:id AND state='running' RETURNING cancel_requested"""
            ),
            dict(id=key, progress=json.dumps(dict(phase=phase, completed=completed))),
        )
        if cancel is not False:
            raise LabError("cancelled")

    try:
        tick("preparing", 0)
        with engine.connect().execution_options(
            isolation_level="REPEATABLE READ"
        ) as main:
            main.exec_driver_sql("SET TRANSACTION READ ONLY")
            main.exec_driver_sql("SET LOCAL statement_timeout='15s'")
            record = main.execute(
                text(
                    """SELECT r.params,d.seed,d.generator_version FROM report_run r
                JOIN dataset d ON d.id=r.dataset_id WHERE r.id=:id"""
                ),
                dict(id=job["run_id"]),
            ).one()
            benchmark(
                main,
                NewRun.model_validate(record.params),
                job["variant"],
                record.seed,
                record.generator_version,
                tick,
                metrics,
            )
        metrics.update(phase="done", completed=30)
        state = "complete"
    except Exception as exc:
        if isinstance(exc, LabError):
            code = str(exc)
        elif getattr(getattr(exc, "orig", exc), "sqlstate", None) in ("57014", "55P03"):
            code = "timeout"
        elif isinstance(exc, (SQLAlchemyError, psycopg.Error)):
            code = "database_error"
        else:
            code = "benchmark_failed"
        print("Job", key, code, type(exc).__name__)
        state = "cancelled" if code == "cancelled" else "failed"
        metrics.update(
            error=code,
            decision="invalid" if code == "result_mismatch" else "inconclusive",
        )
    # One conditional write closes the race with cancellation after the final pair.
    queue.execute(
        text(
            """UPDATE bench_job SET
        state=CASE WHEN cancel_requested THEN 'cancelled' ELSE :state END,
        metrics=CAST(:metrics AS jsonb) || CASE WHEN cancel_requested
            THEN '{"decision":"inconclusive","error":"cancelled"}'::jsonb ELSE '{}'::jsonb END
        WHERE id=:id AND state='running'"""
        ),
        dict(id=key, state=state, metrics=json.dumps(metrics)),
    )
    print("Finished", key, state)
    return True


def run():
    engine = database("worker")
    # Never return the advisory lock session to the source connection pool.
    from sqlalchemy import create_engine

    broker = create_engine(
        engine.url,
        poolclass=NullPool,
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": 3},
    )
    while True:
        try:
            with broker.connect() as queue:
                if register(queue):
                    print("QueryMind worker ready")
                    while True:
                        if not process(engine, queue):
                            sleep(0.25)
        except SQLAlchemyError:
            print("Waiting for the job database")
        sleep(2)


if __name__ == "__main__":
    run()
