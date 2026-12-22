from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    # Frozen copy of the reviewed DDL, independent of later contract changes.
    for statement in Path(__file__).with_name("0001.sql").read_text().split(";"):
        if statement.strip():
            op.execute(statement)
    op.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO neuro_app")
    op.execute("""
        GRANT SELECT, INSERT ON dataset, customer, store_order, capture,
                                data_version, head TO neuro_seed
    """)


def downgrade():
    raise RuntimeError("Snapshot migration is forward-only")
