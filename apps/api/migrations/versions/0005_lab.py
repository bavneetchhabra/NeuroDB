"""Broker jobs without giving the worker write access to reports or source data."""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.execute(
        "ALTER TABLE bench_job ADD COLUMN cancel_requested boolean NOT NULL DEFAULT false"
    )
    op.execute(
        "ALTER TABLE bench_job ADD CONSTRAINT fixed_index CHECK (variant IN ('idx_capture_time','idx_merchant_time'))"
    )
    op.execute(
        "GRANT INSERT (id,run_id,state,variant), UPDATE (cancel_requested) ON bench_job TO neuro_app"
    )
    op.execute(
        "GRANT SELECT ON bench_job, dataset, report_run, capture, store_order, resolution TO neuro_worker"
    )
    op.execute("GRANT UPDATE (state, metrics) ON bench_job TO neuro_worker")
    op.execute(
        "CREATE INDEX bench_pending ON bench_job(created_at) WHERE state='queued'"
    )


def downgrade():
    op.execute("DROP INDEX bench_pending")
    op.execute(
        "REVOKE ALL ON bench_job, dataset, report_run, capture, store_order, resolution FROM neuro_worker"
    )
    op.execute("REVOKE INSERT (id,run_id,state,variant) ON bench_job FROM neuro_app")
    op.execute(
        "ALTER TABLE bench_job DROP CONSTRAINT fixed_index, DROP COLUMN cancel_requested"
    )
