# NeuroDB project instructions

## Where to start
- Read STATUS.md and the requested milestone in docs/06-milestones.md. Use CODEX_PROMPTS.md for scope and the linked specification pages for details. Inspect existing changes before editing. Keep user work intact.
- The editable Markdown and contracts are authoritative. Update them together when a design choice changes. Treat the PDF as a reader's overview.
- Work on the requested milestone. If an instruction is underspecified, choose the simplest implementation consistent with the reference scenario. Record consequential choices in STATUS.md. Do not start by regenerating this repository.
- Preserve the independent miniature in starter/ and tests/test_demo.py. The application must compute from database rows. Do not hard-code row IDs, metrics, probabilities or expected answers in application logic. Keep the expected results independent. Do not weaken tests to force a pass.

## Required visual design
Read docs/09-ui.md before planning or changing frontend work. Match the liquid glass reference at https://liquid-liquid-glass-landing-page-with-real-refract-v1.21st.app across the hero and the real dashboard. Keep the lens, typography, six palettes, interaction details and screenshot checks in scope. Record the direction during S01 and implement from S02. Avoid generic generated UI. Retain the data integrity controls below.

## Product invariants
- Use one local application with Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 17, React and TypeScript. Default to a single backend process and straightforward modules. Add components only as the milestone needs them. Pin tested dependencies in lockfiles. Use Python stdlib for the supplied starter.
- Money is integer paise, dates stored in UTC, intervals half-open. Display INR in the UI. Keep source snapshots immutable. Derived versions, review records and audit events are append-only. Link every run to a version, query, parameters and implementation version.
- Use fixed server-owned parameterized query templates only. Accept no raw SQL, database URLs, executable files or free-form index definitions. Never send records to external models. Bind local demo services to loopback. Keep secrets and generated data outside version control.
- Analyze reads, proposed repairs and physical tuning in separate stages. Review a proposed change before producing an approved branch. Do not automatically mutate a source or deploy. No payment/refund actions. Keep benchmark DDL and EXPLAIN ANALYZE on a separate disposable database with dedicated credentials and timeouts.
- Distinguish observed, conditional and approved results. Mark incomplete searches and unsupported data as unresolved. A model ranks options. It cannot authorize a repair or define certainty. Exact bounds require the complete feasible set under explicit rules. Preserve alternatives and missing data indicators.
- Keep withheld truth and test labels outside all scoring and production paths. Run the baseline even when ML artifacts are missing. Keep results honest, including negative findings. Never assert empirical success without logs.

## Implementation workflow
- Add or extend a test for every behavior. Run `python3 -m unittest discover -s tests -v` now. Use the implementation's documented backend, database, web, and browser checks as they become available. Update README.md with commands that work from a clean checkout. Include a fixture reset that makes a new synthetic dataset without destroying user data.
- Ship keyboard-accessible pages. Use plain words and values with units. Every long task has pending, completed, empty, error and unsupported states. Avoid fake completed jobs and invented chart data.
- When a test cannot run, record the exact reason and how to rerun it. Continue independent work. Leave that gate pending. At completion update STATUS.md with files changed, verified commands, limitations and next milestone. Explain how to demo the change to a student.

## Dataset and evaluation rules
- Keep S06.5 between S06 and S07. Read docs/10-datasets.md before importing, training, timing or exporting. Preserve all completed gates and the Liquid Glass interface.
- Maintain source-specific adapters for Olist, SAP SALT and Stanford RelBench alongside synthetic benchmarks. Check the actual upstream license, gated access, revision, checksum, schema and task suitability. Automate only permitted downloads. Do not accept account terms for a user or redistribute data.
- Preserve raw inputs. Clean, profile and corrupt separate copies. Keep related rows together in chronological splits and withhold evaluation truth, future records and reverse edges. Treat SAP SALT and rel-salt as one family. Exclude the teaching fixture from model fitting and evaluation.
- Load S07 inputs with experiments.freeze.verify_frozen and the observed task projections from docs/10-datasets.md. Use research-v1 for synthetic evaluation and keep the scale-v1 demo separate. Group repeated QueryMind configurations across seeds. Recheck local aggregate exports with make research-audit.
- For S08 reuse the published S07 candidate lists, observed projections and seeds. See docs/11-baselines.md. Keep test metrics sealed until S09 and use validation alone to choose defaults.
- Train genuine models and compare compatible real and synthetic tasks. QueryMind requires actual PostgreSQL execution samples on the isolated lab. Publish aggregate sample sizes, run history, measured metrics and limitations in Research. No invented accuracy, timing, speedup or training history.
- S09 has opened the held-out partitions for a locked selection. Read docs/13-blind-evidence.md and use make evidence to verify existing logs. Keep private traces out of releases. A changed model needs a new independent test cohort.
