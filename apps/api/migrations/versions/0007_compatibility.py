"""Keep model eligibility inputs with each original import."""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.execute("""CREATE TABLE import_profile (
        dataset_id uuid PRIMARY KEY REFERENCES dataset,
        profile jsonb NOT NULL CHECK(jsonb_typeof(profile)='object')
    )""")
    op.execute("GRANT SELECT ON import_profile TO neuro_app,neuro_review")
    op.execute("GRANT INSERT ON import_profile TO neuro_review")


def downgrade():
    raise RuntimeError("Preserve the provenance of imported datasets.")
