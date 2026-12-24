# 07 · Quality, acceptance and operational checks

## Local tooling
Start with Python 3.12 and the standard-library reference tests. The planned app uses Docker Compose, pinned PostgreSQL 17 images, Python 3.12, FastAPI, SQLAlchemy 2 and Alembic. Select a supported Node LTS compatible with the locked React/TypeScript/Vite versions at implementation time. Use a single Python package manager plus a committed lock file. Keep graph libraries in a separate optional environment if platform wheels differ. An 8 GB laptop can start with smaller samples and run one task at a time. 16 GB is a practical planning target for concurrent services. Test the actual machine.

Proposed environment names: APP_DATABASE_URL, MIGRATION_DATABASE_URL, LAB_DATABASE_URL, REVIEWER_TOKEN, OPERATOR_TOKEN, LOCAL_ONLY, MODEL_DIR and RUN_DIR. Put example names and generation instructions in .env.example at S01. Resolve each scoped value only in the relevant service. Use separate random local tokens. Never commit a populated .env. Use loopback for demo ports. Do not request access to real production databases. Run no actual money movement or external deployments. A wider deployment requires a separate access and security review.

### Planned developer commands
The following commands are a target interface for Codex to create. See README.md for implemented commands and docs/10-datasets.md for optional offline data preparation.

| Command to create | Contract |
|---|---|
| make setup | Check prerequisites, install locked packages, explain missing configuration |
| make up / make down | Start local services or stop them while retaining volumes |
| make migrate / make seed | Apply migrations, seed the deterministic fixture idempotently |
| make test | Portable, API, PostgreSQL integration and UI tests, explicit status for unavailable suites |
| make demo | Print local URL and load the known case |
| make generate / make train / make evaluate | Separate observed data, training and private offline scoring |
| make graph-check / make graph / make graph-audit / make graph-replay | Check S07 masks, fit CPU GraphSAGE, audit selected rankers and repeat the experiment. See [S08](12-graphsage.md). |
| make benchmark | Start a disposable lab comparison with a chosen run |
| make evidence | Materialize the report bundle for a selected run |

Document a direct equivalent for each target on Windows. Use an empty fresh local test database for clean-install checks. Never delete an existing volume as a troubleshooting shortcut.

## Acceptance matrix
| ID | Test | Required outcome |
|---|---|---|
| T01 | Run the supplied Python tests | All pass without a database server |
| T02 | Migrate empty PG and rerun seed | One base version, 6 orders, 5 captures and 1 dataset for this seed |
| T03 | Two datasets with reused short IDs | No join or assignment crosses dataset boundaries |
| T04 | Midnight and end-date input | Inclusive start and exclusive end, UTC |
| T05 | Unsupported template, illegal params, unknown city | 422, no unapproved SQL is executed |
| T06 | Two equal amounts, different references | Both retained |
| T07 | Same ref with differing fields | Conflict for manual review |
| T08 | Known fixture | 4 scenarios, INR 12,000 each, correct city ranges |
| T09 | Shared candidate order and fixed assignment | No order used twice |
| T10 | Empty candidate, truncated list or oversized case | Unresolved or too_large, no precise bounds |
| T11 | P2 vs P3 | Scores 0 and 60,000 paise, no persistent write in challenge |
| T12 | P3 → O4, then O5 on a fresh case | Pune endpoints 11,600 and 11,000 respectively |
| T13 | Two concurrent approvals on same head | Exactly one branch, loser receives 409 |
| T14 | Approval retried with same ID and different body | Same body replays, changed body conflicts |
| T15 | Failure between override and audit | Atomic rollback, head unchanged |
| T16 | Restore v0 after multiple decisions | New version with v0 results, old events still visible |
| T17 | Wrong role, missing credential, unauthorized review | 401/403 with no change |
| T18 | Worker endpoint is same as main or lacks lab marker | Abort before any DDL |
| T19 | Same sums, mismatched returned rows | Equality check fails, no index recommendation |
| T20 | Candidate slower or measurement missing | Report negative or inconclusive, no fabricated improvement |
| T21 | Cancel or timeout | Terminal job state, no effect on source and no partial success |
| T22 | Missing model | Rule scores continue, visible fallback badge |
| T23 | Mask graph edges and reverse edges, scramble IDs | No leakage and no dependency on answer-encoded features |
| T24 | Seed and replay | Same seed reproduces observed data and test split |
| T25 | Blind challenge | Hidden answers absent before choice, no approval side effects |
| T26 | Export and UI | Amounts match JSON and include assumptions, units and versions |
| T27 | Keyboard-only review, narrow screen and API outage | Usable controls, readable labels and retry option |
| T28 | Issue outside city after plausible relinking | Retained until ruled out by evidence |
| T29 | Unsupported partial capture or contradictory receipt | Manual review with reason |
| T30 | Ask for a report after approval | Old run pinned, new run uses selected head |
| T31 | Changed file or gated dataset | Abort before processing, preserve original bytes, no implicit access |
| T32 | Duplicate key, invalid amount, orphan or invalid time | Reject or count exclusions under the source protocol |
| T33 | Split and mask audit | No group crosses partitions, hidden siblings or reverse targets remain inaccessible |
| T34 | Staging and serving | PostgreSQL row and missing-link counts match, no private data in the web bundle |
| T35 | Research reproducibility | Repeat seed and compare profiles, validate source eligibility and measured logs before displaying metrics |

## Release and troubleshooting
- Run backend unit and integration checks, frontend typecheck/build and browser flows with the miniature case. CI must not contact third-party data stores or require private evaluation files.
- If the DB is unavailable, verify local service status, URL and migrations. If timing results vary, close competing tasks and repeat pairs. If setup needs a large model, confirm the deterministic fallback boots.
- If equal totals hide different rows, compare each projected row with multiplicity. If a model score looks perfect, rebuild with shuffled IDs, hidden labels and fresh time partitions. If a timeline goes stale, refresh from the current head before retrying a decision.
- Before sharing, remove private data, secrets, virtual environments, trained files with unclear provenance, caches and generated databases. Keep the seed, small reproducible public examples, synthetic measurements with machine details, license notes and release instructions.
