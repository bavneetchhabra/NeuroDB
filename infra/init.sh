#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv migration MIGRATE_PASSWORD
\getenv seed SEED_PASSWORD
\getenv app APP_PASSWORD
CREATE ROLE neuro_migrate LOGIN PASSWORD :'migration';
CREATE ROLE neuro_seed LOGIN PASSWORD :'seed';
CREATE ROLE neuro_app LOGIN PASSWORD :'app';
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO neuro_migrate;
GRANT USAGE ON SCHEMA public TO neuro_app, neuro_seed;
SQL
