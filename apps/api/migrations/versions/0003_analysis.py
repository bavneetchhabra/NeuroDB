"""One immutable analysis per pinned run. Source tables remain read-only."""

from pathlib import Path
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.execute(Path(__file__).with_name("0003.sql").read_text())
    op.execute("GRANT SELECT, INSERT ON run_analysis TO neuro_app")
    op.execute("GRANT INSERT ON finding, candidate TO neuro_app")


def downgrade():
    raise RuntimeError("Preserve saved evidence")
