-- Design reference for Alembic on PostgreSQL 17. Build empty local schemas in migrations.
-- Store currency in paise. IDs O1, P1 etc. are natural IDs within a dataset.
CREATE TABLE dataset (
  id uuid PRIMARY KEY, name text NOT NULL, seed bigint NOT NULL,
  generator_version text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE customer (
  dataset_id uuid NOT NULL REFERENCES dataset, customer_id text NOT NULL,
  home_city text NOT NULL, PRIMARY KEY(dataset_id,customer_id)
);
CREATE TABLE store_order (
  dataset_id uuid NOT NULL REFERENCES dataset, order_id text NOT NULL,
  customer_id text NOT NULL, merchant text NOT NULL, city text NOT NULL,
  ordered_at timestamptz NOT NULL, total_paise bigint NOT NULL CHECK (total_paise>0),
  PRIMARY KEY(dataset_id,order_id),
  FOREIGN KEY(dataset_id,customer_id) REFERENCES customer(dataset_id,customer_id)
);
CREATE TABLE capture (
  dataset_id uuid NOT NULL REFERENCES dataset, payment_id text NOT NULL,
  merchant text NOT NULL, provider_ref text NOT NULL, captured_at timestamptz NOT NULL,
  amount_paise bigint NOT NULL CHECK(amount_paise>0), observed_order_id text,
  PRIMARY KEY(dataset_id,payment_id)
  -- Preserve duplicates and bad raw identifiers for inspection.
);
CREATE TABLE data_version (
  dataset_id uuid NOT NULL REFERENCES dataset, version_no int NOT NULL CHECK(version_no>=0),
  parent_no int, actor text NOT NULL, reason text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(dataset_id,version_no),
  FOREIGN KEY(dataset_id,parent_no) REFERENCES data_version(dataset_id,version_no),
  CHECK ((version_no=0 AND parent_no IS NULL) OR
         (version_no>0 AND parent_no IS NOT NULL AND parent_no=version_no-1))
);
CREATE TABLE head (
  dataset_id uuid PRIMARY KEY REFERENCES dataset, version_no int NOT NULL,
  FOREIGN KEY(dataset_id,version_no) REFERENCES data_version
);
CREATE TABLE resolution (
  dataset_id uuid NOT NULL, version_no int NOT NULL, payment_id text NOT NULL,
  assigned_order_id text, excluded boolean NOT NULL DEFAULT false,
  PRIMARY KEY(dataset_id,version_no,payment_id),
  FOREIGN KEY(dataset_id,version_no) REFERENCES data_version,
  FOREIGN KEY(dataset_id,payment_id) REFERENCES capture,
  FOREIGN KEY(dataset_id,assigned_order_id) REFERENCES store_order,
  CHECK ((excluded AND assigned_order_id IS NULL) OR (NOT excluded AND assigned_order_id IS NOT NULL))
);
CREATE TABLE report_run (
  id uuid PRIMARY KEY, dataset_id uuid NOT NULL, version_no int NOT NULL,
  template text NOT NULL CHECK(template IN ('Q1','Q2','Q3')), params jsonb NOT NULL,
  engine_version text NOT NULL, model_versions jsonb NOT NULL, result jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(dataset_id,version_no) REFERENCES data_version
);
CREATE TABLE finding (
  id uuid PRIMARY KEY, run_id uuid NOT NULL REFERENCES report_run,
  payment_id text NOT NULL, kind text NOT NULL, evidence jsonb NOT NULL,
  UNIQUE(run_id,payment_id,kind)
);
CREATE TABLE candidate (
  finding_id uuid NOT NULL REFERENCES finding, order_id text NOT NULL,
  rank_score double precision, reasons jsonb NOT NULL, PRIMARY KEY(finding_id,order_id)
);
CREATE TABLE review_event (
  id uuid PRIMARY KEY, dataset_id uuid NOT NULL REFERENCES dataset, request_id uuid NOT NULL,
  actor text NOT NULL, action text NOT NULL CHECK(action IN ('approve','reject','defer','restore')),
  finding_id uuid REFERENCES finding, old_version int NOT NULL, new_version int,
  body jsonb NOT NULL, result jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(dataset_id,request_id),
  FOREIGN KEY(dataset_id,old_version) REFERENCES data_version,
  FOREIGN KEY(dataset_id,new_version) REFERENCES data_version
);
CREATE TABLE bench_job (
  id uuid PRIMARY KEY, run_id uuid NOT NULL REFERENCES report_run, variant text NOT NULL,
  state text NOT NULL CHECK(state IN ('queued','running','complete','failed','cancelled')),
  metrics jsonb, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX capture_scope ON capture(dataset_id,merchant,amount_paise,captured_at);
CREATE INDEX order_lookup ON store_order(dataset_id,merchant,total_paise,ordered_at);
CREATE INDEX run_timeline ON report_run(dataset_id,version_no,created_at);
