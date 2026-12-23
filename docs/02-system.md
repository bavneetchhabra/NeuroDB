# 02 · How the parts communicate

Use a modular monolith. One backend, one web client and a local database are enough to start. Add one benchmark worker and an isolated second PostgreSQL instance at S06. A user request must stay responsive during repeated timings. Train models from a separate offline command.

```mermaid
flowchart TD
  U[Analyst or reviewer] --> W[React interface]
  W --> A[FastAPI]
  A --> R[Report service]
  A --> V[Review service]
  R --> D[DataDNA]
  D --> P[ProofDB]
  P --> Q[Question ranking]
  V --> H[(Snapshots and audit)]
  R --> H
  Q --> H
  A --> J[Benchmark jobs]
  J --> B[QueryMind worker]
  B --> S[(Disposable copy)]
  B --> H
```

## Suggested repository layout at completion
| Path | Ownership |
|---|---|
| apps/api/neurodb/ | config, typed API routes, application services, DB adapters |
| apps/api/migrations/ | Alembic revisions plus local privileges |
| apps/api/neurodb/quality/ | deterministic checks, optional anomaly scoring |
| apps/api/neurodb/repair/ | candidate generation, graph features, enumeration and impact |
| apps/api/neurodb/tuning/ | fixed query templates, index catalog, plan parser and worker |
| apps/web/src/ | screens, API bindings, shared components and charts |
| experiments/ | offline generation, splits, fitting, evaluation, model cards |
| infra/ | Compose, example environment, readme and local initialization |
| tests/ | portable tests retained, API contracts, integration and end-to-end |
| artifacts/ | locally generated models, reports and measurements, Git ignored |

## Data ownership
Use contracts/schema.sql as the proposed schema. Translate it to reviewed migrations, then run migration tests on PostgreSQL. The raw dataset is a snapshot. Customer, order and capture records can only be inserted by the local seed tool. The application reads them. Capture.observed_order_id can be invalid. Its absence of an FK is intentional. This preserves the evidence of a broken import. The reviewed assignment has a composite FK scoped to the correct dataset. Test cross-dataset rejection.

```mermaid
erDiagram
  DATASET ||--o{ CUSTOMER : contains
  CUSTOMER ||--o{ STORE_ORDER : places
  DATASET ||--o{ CAPTURE : imports
  DATASET ||--|{ DATA_VERSION : tracks
  DATA_VERSION ||--o{ RESOLUTION : holds
  CAPTURE ||--o{ RESOLUTION : changes
  STORE_ORDER o|--o{ RESOLUTION : assigned
  DATA_VERSION ||--o{ REPORT_RUN : pins
  REPORT_RUN ||--o{ FINDING : flags
  FINDING ||--o{ CANDIDATE : suggests
  FINDING o|--o{ REVIEW_EVENT : documents
  REPORT_RUN ||--o{ BENCH_JOB : measures
```

### Version protocol
- Version zero has no overrides. A later version stores a **complete copy of the small override set** plus the new decision, never the whole raw dataset. The view resolves exclusion first, then an assigned ID, then the observed ID. An unresolved capture with no order is omitted by a normal join. Show its count and value separately.
- Each completed report_run pins a dataset, version, coded query, parameters, rule revision and model versions. Give each run a new ID. At analysis time acquire a consistent read snapshot. Do not hold a live DB transaction open while someone reads the screen.
- Approve, reject, defer and restore require an authenticated local reviewer and a request ID. Begin a transaction. Lock head for the dataset with SELECT FOR UPDATE. Check request ID under that lock before freshness. Identical actor and payload returns the saved result. Different reuse returns 409. Recheck actor, dataset, expected version, finding, current evidence and valid single-use assignment, including unchanged raw links. Reject a second final decision on the same finding. An earlier defer permits a final decision.
- For a successful approval create version n+1, insert the changed override along with all other current overrides, append a review event, update head, then commit together. Never physically remove the duplicate. An exclusion only marks the repeated row. Reject and defer append audit entries without moving head. Restore copies the target override set into a new latest version and records the target number. Roll back the whole transaction if any step fails.
- The SQL schema is a design skeleton. Enforce cross-record rules in transaction services, including candidate membership, between-table ownership and immutable resolved assignments. Restrict raw table and audit permissions in migrations. A model never obtains a write role.
- Keep the benchmark job mutable for progress, the evidence output versioned. A worker reclaims no abandoned database automatically. On unexpected exit mark the job failed and create a new isolated copy for a retry.

### Seed mapping
Load starter/fixture.json into an empty dataset. Map id to order_id/payment_id, order_id in payments to observed_order_id, ref to provider_ref, total and amount to paise, and minute to 2026-11-12 00:00 UTC plus that many minutes. M1 is a synthetic multi-city merchant. Generate one sample customer per order for this tiny seed. Set order.city from the order, never from the customer profile. Use the entire UTC date for the first report.

### Isolation and performance
Keep analysis and benchmark credentials separate. Initialize the worker from a generated fixture or a synthetic snapshot under a unique local lab identifier. Provision an identical dataset, overrides and planner statistics for both variants. Copy no labels, reviewer tokens or application credentials. Choose the target from server configuration, verify the lab marker and separate instance, and abort if endpoints coincide. Run the fixed read report under a restricted connection and an explicit statement timeout. Use a dedicated DDL account only inside the lab. Return metrics only. No SQL strings in the job API.

## S06.5 · [Dataset integration](10-datasets.md)

Offline adapters read source-specific files under artifacts/datasets. The API has no mount for raw, clean or private evaluation data. Publish only audited aggregates for the browser build. Test observed projections in temporary PostgreSQL tables. Pass authorized benchmark projections only to the separate S06 worker.
