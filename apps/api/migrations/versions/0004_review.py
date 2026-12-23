"""Append-only decisions and a single mutable pointer, isolated from analysis."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute(
        """
        GRANT SELECT ON head, data_version, resolution, capture, store_order,
            report_run, finding, candidate, run_analysis, review_event TO neuro_review
    """
    )
    op.execute("GRANT INSERT ON data_version, resolution, review_event TO neuro_review")
    op.execute("GRANT UPDATE (version_no) ON head TO neuro_review")
    op.execute(
        """
        CREATE UNIQUE INDEX one_final_decision ON review_event(finding_id)
        WHERE action IN ('approve','reject')
    """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX one_override_per_order ON resolution(dataset_id,version_no,assigned_order_id)
        WHERE assigned_order_id IS NOT NULL
    """
    )
    op.execute(
        """
        CREATE INDEX audit_timeline ON review_event(dataset_id,created_at DESC,id DESC)
    """
    )
    op.execute(
        """
        ALTER TABLE review_event ADD CONSTRAINT review_transition CHECK (
            (action='restore') = (finding_id IS NULL) AND
            CASE WHEN action IN ('approve','restore')
                 THEN new_version IS NOT NULL AND new_version=old_version+1
                 ELSE new_version IS NULL END)
    """
    )


def downgrade():
    raise RuntimeError("Preserve approved versions and audit history")
