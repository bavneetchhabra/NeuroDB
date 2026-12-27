"""Append-only CSV snapshots. No new direct write permissions on source tables."""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    op.execute("""CREATE TABLE import_archive(
        dataset_id uuid PRIMARY KEY REFERENCES dataset,
        archived_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("GRANT SELECT ON import_archive TO neuro_app,neuro_review")
    op.execute("""
    CREATE FUNCTION public.import_csv(k uuid, title text, orders jsonb, payments jsonb)
    RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    BEGIN
        IF jsonb_array_length(orders) NOT BETWEEN 1 AND 5000 OR
           jsonb_array_length(payments) NOT BETWEEN 1 AND 5000 THEN
           RAISE EXCEPTION 'Unsupported import size';
        END IF;
        INSERT INTO public.dataset(id,name,seed,generator_version) VALUES(k,'CSV · '||title,0,'csv-v1');
        INSERT INTO public.customer SELECT k,'order-'||o.id,o.city
          FROM jsonb_to_recordset(orders) o(id text,city text);
        INSERT INTO public.store_order SELECT k,id,'order-'||id,merchant,city,stamp,amount
          FROM jsonb_to_recordset(orders) o(id text,merchant text,city text,stamp timestamptz,amount bigint);
        INSERT INTO public.capture SELECT k,id,merchant,ref,stamp,amount,order_id
          FROM jsonb_to_recordset(payments) p(id text,merchant text,ref text,stamp timestamptz,amount bigint,order_id text);
        INSERT INTO public.data_version(dataset_id,version_no,actor,reason) VALUES(k,0,'local-operator','CSV import');
        INSERT INTO public.head VALUES(k,0);
    END $$""")
    op.execute("""
    CREATE FUNCTION public.archive_csv(k uuid, expected int)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    BEGIN
        PERFORM 1 FROM public.head h JOIN public.dataset d ON d.id=h.dataset_id
         WHERE d.id=k AND d.generator_version='csv-v1' AND h.version_no=expected FOR UPDATE OF h;
        IF NOT FOUND OR EXISTS(SELECT FROM public.bench_job j JOIN public.report_run r ON r.id=j.run_id
          WHERE r.dataset_id=k AND j.state IN ('queued','running')) THEN RETURN false; END IF;
        INSERT INTO public.import_archive(dataset_id) VALUES(k) ON CONFLICT DO NOTHING;
        RETURN FOUND;
    END $$""")
    for name in ("import_csv(uuid,text,jsonb,jsonb)", "archive_csv(uuid,int)"):
        op.execute(f"REVOKE ALL ON FUNCTION public.{name} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION public.{name} TO neuro_review")


def downgrade():
    raise RuntimeError("Preserve imported snapshots and their archive status.")
