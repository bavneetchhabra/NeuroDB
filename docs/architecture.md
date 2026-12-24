# Architecture

NeuroDB serves the [React dashboard](../apps/web/src) and [FastAPI endpoints](../apps/api/neurodb/api.py) on the same loopback address. PostgreSQL holds immutable snapshots, report runs and review history. The benchmark worker uses a separate database. Model fitting and evaluation run offline.

## How the parts fit

```mermaid
flowchart LR
  Browser[React and TypeScript] --> API[FastAPI]
  API --> R[Bound reports and ProofDB]
  R --> D[(PostgreSQL snapshots)]
  API --> V[Reviewer transaction]
  V --> D
  API --> J[Fixed benchmark queue]
  J --> W[Worker]
  W --> L[(Disposable PostgreSQL lab)]
  W --> J
  O[Observed training splits] --> T[Classical models and GraphSAGE]
  T --> S[Validation selection]
  S --> P[Observed predictions]
  P --> E[Offline evaluator]
  H[Held-out truth] --> E
  E --> A[Audited aggregates]
  A --> Browser
```

```mermaid
erDiagram
    DATASET ||--|| HEAD : selects
    DATASET ||--|{ DATA_VERSION : versions
    DATASET ||--o{ CUSTOMER : owns
    CUSTOMER ||--o{ STORE_ORDER : places
    DATASET ||--o{ CAPTURE : holds
    STORE_ORDER o|--o{ CAPTURE : observed
    DATA_VERSION ||--o{ RESOLUTION : records
    CAPTURE ||--o{ RESOLUTION : receives
    DATA_VERSION ||--o{ REPORT_RUN : pins
    REPORT_RUN ||--o| RUN_ANALYSIS : explains
    REPORT_RUN ||--o{ FINDING : identifies
    FINDING ||--o{ CANDIDATE : permits
    DATASET ||--o{ REVIEW_EVENT : audits
    REPORT_RUN ||--o{ BENCH_JOB : measures
```

## Reports and API

The [OpenAPI contract](../contracts/openapi.json) describes the routes under `/api/v1`. The [migrations](../apps/api/migrations/versions) enforce dataset membership and database role permissions. An observed order identifier may have no matching order. The application preserves that evidence in the raw snapshot.

1. `GET /datasets` lists snapshots. `GET /runs?dataset_id=…` returns the report catalog, cities and merchants.
2. `POST /runs` binds a dataset, version, half-open UTC interval and [query template](../contracts/queries.sql). Q1 requires a city, Q2 groups by city and Q3 requires a merchant. The maximum interval is 31 days. Money uses integer paise.
3. `GET /runs/{run_id}` returns the saved report. The joined total and the number and value of unlinked payments come from one repeatable-read transaction. For a city report the unlinked amount spans all cities.
4. `POST /runs/{run_id}/scenarios` saves an analysis once. `GET` on the same path pages through compatible assignments. The sibling `findings` and `evidence` endpoints expose the reasoning and a read-only export.

## Reconstruction

[DataDNA](../apps/api/neurodb/quality.py) groups captures by merchant and provider reference. Exact retries count once in a conditional preview. Conflicting records require investigation. A missing link can match an order with the same merchant and amount in the preceding 30 minutes. A city filter must not exclude an otherwise eligible order.

[ProofDB](../apps/api/neurodb/proof.py) keeps fixed assignments, splits the payment–order graph into connected components and enumerates assignments without reusing an order. It withholds exact bounds if the search is incomplete. A model can rank eligible orders but cannot remove one from the feasible set.

For a city report, the width is the maximum feasible total minus the minimum. [The decision engine](../apps/api/neurodb/decision.py) groups scenarios by each possible receipt answer.

```text
guaranteed reduction = current width − largest width after any feasible answer
```

The challenge picks the largest positive reduction, breaking ties by payment ID. It abstains if no single receipt guarantees progress. In the [reference case](../contracts/golden.json), both possible orders for P2 are in Pune. P3 can change the city, so checking P3 settles the total without resolving every order.

## Review and restore

[Review](../apps/api/neurodb/review.py) locks the dataset head inside a transaction and checks request replay before freshness. Reusing the same request ID and payload returns the original result. Conflicting reuse or a stale head returns HTTP 409. The service rechecks the dataset, finding, evidence and order availability before applying a decision.

Approval copies the current overrides into a new version and commits the update, audit event and head change together. Reject and defer record the decision without advancing the head. Restore creates a new version with an earlier override set. Prior reports remain pinned to their original versions.

## Benchmark isolation

The [worker](../apps/api/neurodb/worker.py) takes saved report parameters and a fixed index choice. The [lab](../apps/api/neurodb/lab.py) rejects the main database and any target without the expected marker. It creates two copies, refreshes statistics and checks full row equality, including duplicates and ordering where required.

After two warm-ups per layout, the lab times 30 pairs in alternating order. The [decision policy](../apps/api/neurodb/metrics.py) requires at least 10% median read improvement, at most 5% p95 deterioration, at most 15% insert slowdown and no more than 50 MiB of additional storage. An accepted trial is advisory. The worker never applies the index to the application database.

## Research boundary

The [research pipeline](reproduction.md) separates observed inputs from private labels. The dashboard receives aggregate reports. Without local model artifacts the application uses deterministic rules. See [validation](validation.md) for model selection and [held-out evaluation](evaluation.md) for measured outcomes.
