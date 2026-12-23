#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv ddl LAB_DDL_PASSWORD
\getenv reader LAB_READ_PASSWORD
\getenv marker LAB_MARKER
CREATE ROLE lab_ddl LOGIN PASSWORD :'ddl';
CREATE ROLE lab_read LOGIN PASSWORD :'reader';
ALTER ROLE lab_read SET default_transaction_read_only = on;
REVOKE ALL ON DATABASE neuro_lab FROM PUBLIC;
GRANT CONNECT ON DATABASE neuro_lab TO lab_read,lab_ddl;
GRANT CREATE ON DATABASE neuro_lab TO lab_ddl;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO lab_read,lab_ddl;
CREATE TABLE public.lab_marker (value text PRIMARY KEY);
INSERT INTO public.lab_marker VALUES (:'marker');
GRANT SELECT ON public.lab_marker TO lab_read,lab_ddl;
GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO lab_read,lab_ddl;
SQL
