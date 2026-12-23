#!/bin/sh
# Also run before upgrading volumes that predate the review role.
set -eu
psql -v ON_ERROR_STOP=1 --username "${POSTGRES_USER:-postgres}" --dbname "$POSTGRES_DB" <<'SQL'
\getenv review REVIEW_PASSWORD
SELECT format('CREATE ROLE neuro_review LOGIN PASSWORD %L', :'review')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname='neuro_review') \gexec
GRANT USAGE ON SCHEMA public TO neuro_review;
SQL
