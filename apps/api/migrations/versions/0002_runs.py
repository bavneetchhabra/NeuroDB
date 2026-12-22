"""Append-only run history, no new source privileges."""
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.execute("GRANT INSERT ON report_run TO neuro_app")


def downgrade():
    op.execute("REVOKE INSERT ON report_run FROM neuro_app")
