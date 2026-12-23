-- Migration 0003. Immutable results separate from the initial observed run.
CREATE TABLE run_analysis (
  run_id uuid PRIMARY KEY REFERENCES report_run,
  rules_version text NOT NULL,
  proof jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
