# NeuroDB progress

**Project repository** [bavneetchhabra/NeuroDB](https://github.com/bavneetchhabra/NeuroDB). Push completed work to `origin/main` using the project owner’s configured Git identity. Preserve existing history and omit assistant co-author trailers.

**Next target** S03. S01 and S02 passed local checks.

| ID | Work | Status | Evidence to add |
|---|---|---|---|
| S00 | Reference example | Ready | Python 3.12, unittest discovery. Recheck on your machine. |
| S01 | PostgreSQL and seed | Verified locally | See 2026-12-22 verification below |
| S02 | Reports and initial UI | Verified locally | See S02 notes and artifacts/s02/ |
| S03 | Integrity and alternatives | Planned | exact fixture parity |
| S04 | One Receipt Challenge | Planned | paired worlds and score |
| S05 | Review and branches | Planned | rollback and race tests |
| S06 | QueryMind | Planned | paired measurements and equality |
| S07 | ML baselines | Planned | held-out evaluation |
| S08 | GraphSAGE | Planned | leakage audit and comparison |
| S09 | Evidence report | Planned | experiment bundle |
| S10 | Release | Planned | independent setup rehearsal |

## Design requirement
Use docs/09-ui.md for all UI milestones starting with S02. Record which screenshot sizes, theme and lens interactions you actually checked.

## Session log
Append date, milestone, change summary, commands and outcomes, blockers, decisions, next action. Mark verified only after the milestone's checks actually pass.

### 2026-12-22 · S01
- Added compose.yaml, infra role initialization and secret generator, .env.example, Makefile, apps/api Dockerfile, dependency lock, database adapter, frozen Alembic schema, fixture mapping, seed and FastAPI routes. Added tests/test_foundation.py, apps/api/test_database.py, .github/workflows/foundation.yml and README commands. No Git metadata in this folder. Starter and contracts preserved.
- One transaction imports UTC times, integer paise and a synthetic customer per order. A canonical fixture digest determines the seed and base UUID. A repeated import conflicts on that UUID and leaves history untouched. Reset uses a new UUID. Only the migration role owns tables. API reads and seed inserts use separate credentials. No host database port.
- Verified python3 -m unittest discover -s tests -v on Python 3.14.6 (15 before, 17 after), python3 -m compileall -q apps infra, sh -n infra/init.sh, Ruby YAML parsing and Make dry runs. These checks do not exercise containers.
- make setup failed at docker compose version with "make: docker: No such file or directory". No local psql or Python 3.12. Local uv download failed and installation approval was declined. CI has not run. On a Docker host run make setup, make test, make demo and both README curls. Lock installation, empty PG17 migration, seed twice, six orders/five captures, permission failures, cross-dataset FK rejection, fresh import and API responses remain unverified. Show a student the stable dataset UUID and version zero after two seeds, then both snapshots after make reset.
- Next after the gate is S02. Inspect the live reference linked in docs/09-ui.md before frontend work. Carry Schibsted Grotesk, animated pastel aurora, floating glass navigation, geometric details and crisp workspace typography across all screens. Drag a real refractive lens over letters with touch, mouse and keyboard. Test fallback, reduced motion, contrast, every action and persistence of Aurora, Sunset, Ocean, Candy, Midnight and Forest. Compare landing and workspace screenshots at 1440×900, 768×1024 and 390×844. No browser, visual or reference interaction checks performed in S01.

### 2026-12-22 · S01 verification
- Ran in Desktop/Skills/Projects/NeuroDB. Docker Desktop shut down during initial builds. Relaunched it, pulled postgres:17.6-bookworm and completed make setup, Compose config validation, make test, make demo and a second make seed. Repeated make test against a fresh disposable PostgreSQL instance. Local output saved to artifacts/s01/checks.log (ignored). Hosted CI has not run.
- All 17 portable tests and the PostgreSQL integration test passed. The latter exercised pre-migration 503 responses, Alembic 0001, an empty list, two imports yielding one dataset at version 0 with six orders and five captures, UTC and paise storage, restricted app writes, a fresh import preserving the original and cross-dataset rejection.
- Live demo on 127.0.0.1:8000 returned ready=true with migration 0001. Both seeds returned ea4376ae-b54d-54a7-9f03-13a45df08c06. GET /api/v1/datasets returned that one snapshot at version 0. Show the list before and after make seed to demonstrate idempotence.
- Next is S02, starting with the visual reference and three report templates. No frontend work in this check.


### 2026-12-22 · S02 verification
- Added apps/api/neurodb/reports.py, migration 0002, API routes and test_reports.py. Updated test_database.py, Alembic setup, Compose, docs/04-interfaces.md and contracts/openapi.json. Source fixture, independent miniature, golden data and query definitions remain unchanged.
- GET /api/v1/runs?dataset_id=… supplies filter options and the three SQL previews from the same catalog the backend executes. POST /api/v1/runs creates a repeatable-read snapshot of results and omissions and appends a run with request, rule version and model metadata. GET /api/v1/runs/{run_id} reads the stored result. Only INSERT was added on report_run. City reports count unlinked captures across the interval before city filtering. Ledger omissions are merchant-specific. Dates are UTC, start inclusive, end exclusive, up to 31 days.
- Added apps/web with React, TypeScript, Vite, lockfile, local Schibsted Grotesk and OFL, SVG lens, palette, responsive reports, read-only preview and Playwright checks. FastAPI serves the build on the same loopback port. Updated Makefile, README and the local-check workflow in .github/workflows/foundation.yml.
- Verified make setup (including npm ci, TypeScript and Vite), make test (17 portable tests and a PostgreSQL 17 integration flow), make demo, make browser. Confirmed 0001 to 0002 upgrade on the existing demo and a fresh migration on testdb. Checked T03–T05, saved results, source and history permissions, OpenAPI fields, UTC boundaries, merchant scope, safe integers and unsupported inputs. Results in ignored artifacts/s02/build.log, backend.log and browser.log. Hosted CI has not run.
- Used Chrome to inspect the live 21st.app reference including drag, scroll and all six palettes. Compared reference-{width}.jpg and reference-{width}-preview.jpg with hero-{width}.jpg and workspace-{width}.jpg in artifacts/s02 at 1440×900, 768×1024 and 390×844. Preserved the floating capsule, two-line display headline, geometric background and translucent rail. On smaller screens the lens starts above the headline to avoid blocking controls. The palette moves below the workspace, the mobile rail becomes a native selector and the ledger stacks amount and timestamp to avoid clipping. See payments-390.jpg.
- Tested Chrome mouse, emulated touch, keyboard movement/reset, focus, reduced motion, animation, forced frosted fallback, all six swatches and reload, navigation, SQL, empty results, retries and unsupported datasets. Playwright used simulated API failures and dataset options for exceptional states. Real results came from PostgreSQL. Pixel checks detected displaced glyphs at all sizes and no changes in the sampled outside strip. The lowest sampled desktop intro body contrast was 7.55 to 1. Automated axe checks passed on the default workspace. Other browsers, physical devices and screen readers remain unverified.
- Interview demo at http://127.0.0.1:8000/ — drag the lens, open City total, compare Pune ₹10,000 with two omissions worth ₹1,600, then show Bengaluru ₹800 under By city. Inspect both ₹400 captures in the merchant ledger and the bound SQL. These are observed results. S03 adds DataDNA detection and ProofDB alternatives.
