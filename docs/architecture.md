# Architecture

NeuroDB serves the [React dashboard](../apps/web/src) and [FastAPI endpoints](../apps/api/neurodb/api.py) on the same loopback address. PostgreSQL holds immutable snapshots, report runs and review history. The benchmark worker uses a separate database. Model fitting and evaluation run offline.

## How the parts fit

```mermaid
flowchart LR
  Browser[React and TypeScript] --> API[FastAPI]
  API --> R[Bound reports and ProofDB]
  R --> D[(PostgreSQL snapshots)]
  API --> C[CSV validator and operator import]
  C --> D
  C --> M[Compatibility and drift]
  T --> B[Verified numeric exports]
  B --> M
  M --> R
  R --> G[Versioned neighborhood and preview]
  G --> Browser
  API --> V[Reviewer transaction]
  V --> D
  API --> J[Fixed benchmark queue]
  J --> W[Worker]
  W --> L[(Disposable PostgreSQL lab)]
  W --> J
  O[Observed training splits] --> T[Classical models and GraphSAGE]
  T --> X[Verified synthetic Tree SHAP summaries]
  X --> Browser
  T --> S[Validation selection]
  S --> P[Observed predictions]
  P --> E[Offline evaluator]
  H[Held-out truth] --> E
  E --> A[Audited aggregates]
  A --> Browser
```

```mermaid
erDiagram
    DATASET ||--o| IMPORT_ARCHIVE : retires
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

An analysis reads only the rows that can affect its report. [The loader](../apps/api/neurodb/scope.py) starts with the report dates plus one hour on each side. It then follows shared orders, reused references and payments competing for the same order until nothing new appears, however far away those rows are. [Tests](../tests/test_scope.py) compare the result with an analysis of every row. The two-second limit covers loading and analysis together. If it expires, the bounds are withheld.

Median of three local runs for a Pune total on synthetic data with about 5% of links removed. Both methods gave identical results.

| Orders in dataset | Report length | Load every row | Load connected rows |
|---|---|---:|---:|
| 100,000 | 1 day | 0.96 s | 0.09 s |
| 100,000 | 30 days | 1.58 s | 1.42 s |
| 400,000 | 1 day | 5.59 s | 0.39 s |
| 400,000 | 7 days | 6.56 s | 1.52 s |

These timings ran without the two-second limit. A 30-day report on 400,000 orders still exceeds it, because most of the dataset is then relevant.

[ProofDB](../apps/api/neurodb/proof.py) keeps fixed assignments, splits the payment–order graph into connected components and solves each one separately without reusing an order. Components with at most 256 combinations keep every assignment. For a larger one, [the matching solver](../apps/api/neurodb/matching.py) finds the lowest and highest city totals with shortest augmenting paths and keeps only links that appear in some complete assignment. Both methods are exact. All payments in a component share one amount, so a city total depends only on how many of them use an order in that city. Counting the assignments of a large component has no known efficient method, so `scenario_count` is omitted. It withholds exact bounds if the search is incomplete. Linked payments that could trade orders form strongly connected groups. A group withholds its cities only when it crosses the report boundary and spans more than one city. Otherwise relinking permutes equal amounts and leaves every city total unchanged. Rules version `proof-2` introduced this check. Saved `proof-1` analyses stay unchanged and need a new run before review. A model can rank eligible orders but cannot remove one from the feasible set.

For a city report, the width is the maximum feasible total minus the minimum. [The decision engine](../apps/api/neurodb/decision.py) groups scenarios by each possible receipt answer.

```text
guaranteed reduction = current width − largest width after any feasible answer
```

The challenge picks the largest positive reduction, breaking ties by payment ID. If no single receipt guarantees progress, it picks the receipt with the largest reduction guaranteed after a best second check. If that is also zero, or the group was solved without a list, it picks the largest mean reduction across feasible answers and labels it as not guaranteed. The mean is not a probability. The `basis` field records which rule applied. The S09 evaluation replays the earlier one-check policy, `scores`, unchanged. In the [reference case](../contracts/golden.json), both possible orders for P2 are in Pune. P3 can change the city, so checking P3 settles the total without resolving every order.

### How the answers are checked

[The engine tests](../tests/test_engine.py) compare complete answers with a second solver that tries every possibility. It is written from the matching rules and shares no logic with the engine. Each run checks 5,200 generated cases with one to ten payments. They mix retries, recorded and reviewed links, possible swaps, payments on both sides of a report edge and six kinds of invalid evidence.

The comparison covers every range, mapping, conflict, withheld city and ledger row. It runs both solving methods, adds receipts, shuffles the input and inserts unrelated rows. The test fails if any important kind of case becomes rare. Agreement shows that the engine follows its rules. It does not show that the rules fit a real store.

## Review and restore

[Review](../apps/api/neurodb/review.py) locks the dataset head inside a transaction and checks request replay before freshness. Reusing the same request ID and payload returns the original result. Conflicting reuse or a stale head returns HTTP 409. The service rechecks the dataset, finding, evidence and order availability before applying a decision.

Approval copies the current overrides into a new version and commits the update, audit event and head change together. Reject and defer record the decision without advancing the head. Restore creates a new version with an earlier override set. Prior reports remain pinned to their original versions.

## Benchmark isolation

The [worker](../apps/api/neurodb/worker.py) takes saved report parameters and a fixed index choice. The [lab](../apps/api/neurodb/lab.py) rejects the main database and any target without the expected marker. It creates two copies, refreshes statistics and checks full row equality, including duplicates and ordering where required.

After two warm-ups per layout, the lab times 30 pairs in alternating order. The [decision policy](../apps/api/neurodb/metrics.py) requires at least 10% median read improvement, at most 5% p95 deterioration, at most 15% insert slowdown and no more than 50 MiB of additional storage. An accepted trial is advisory. The worker never applies the index to the application database.

## Research boundary

The [research pipeline](reproduction.md) separates observed inputs from private labels. The dashboard receives aggregate reports and an optional set of anonymous synthetic validation feature vectors with contributions. Without local model artifacts the application uses deterministic rules. See [validation](validation.md) for model selection and [held-out evaluation](evaluation.md) for measured outcomes.

## Snapshot extensions and local read access

Migration 0006 leaves 0001–0005 intact. The original contract snapshot remains byte-identical to 0001. The current schema adds import_archive with dataset_id as primary key and foreign key to dataset.id, and archived_at as a required timestamp. The role neuro_review can execute two fixed PostgreSQL functions. Their owner privileges are scoped by explicit table names, a fixed search path and revoked public execution. FastAPI verifies the operator credential before use. Database grants alone do not authenticate a browser user.

- POST `/imports` takes a bounded JSON envelope containing two CSV strings and optional field maps. Preview uses no database writes. With commit=true the server revalidates, allocates a fresh UUID and submits typed JSON parameters. The function writes dataset, order-scoped customer placeholders, orders, captures, version zero and head atomically. No incoming text becomes a filename, expression, SQL identifier or command.
- POST `/datasets/{dataset_id}/archive` locks the head, verifies the CSV generator and current version and appends an archive marker. An advisory transaction lock serializes job creation with archival. API reads check the marker. Existing open pages and exported files may retain previously displayed data.
- GET `/runs/{run_id}/relationships` joins scoped captures to the pinned resolution and order. It includes relevant out-of-window findings and limits graph neighborhoods. A selected order filters local matchings in memory. A graph world is one feasible assignment. The separate offline PyG graph has typed feature vectors and masked message edges.
- GET `/runs/{run_id}/explanation` reconstructs the scored pair from saved lag evidence, checks the bundle version, and validates the tree sum against the persisted score. The API uses numeric arrays only. See [model provenance](reproduction.md#explain-the-saved-models).
- GET `/benchmarks/history` returns up to three recent completed scale-v1 jobs per template with recorded SQL. It checks the fixed variant, recomputes summaries and decision from raw pairs and excludes imports, educational fixtures and incomplete jobs. Read access to an individual active job still follows the local trust boundary. QueryMind operates on isolated copies only.

## CSV inference API

All paths below use the `/api/v1` prefix. See [OpenAPI](../contracts/openapi.json). Migration 0007 adds `import_profile(dataset_id, profile)` with a primary key referencing dataset. The review role has insert and read access. The app role has read access. Earlier migrations, original rows and existing runs are preserved.

| Method and path | Contract |
| --- | --- |
| GET `/samples/{name}` | Returns two synthetic CSV strings keyed by orders and payments. Allowed names are compatible, partial, incompatible, missing, retries and unusual. Other names return 404. |
| POST `/imports?commit=false` | Operator bearer token required. Send orders and payments CSV strings, optional name, mapping, domain, unit and mode. Returns files, errors, invalid count, warnings and compatibility. No scoring or writes. |
| POST `/imports?commit=true` | Repeat the envelope with a valid name. Rechecks all input and inserts the profile and snapshot atomically. Returns the dataset ID. Invalid rows, units or forced unsupported hybrid return 422. |
| POST `/runs` | Same bound template and filter contract. Imported runs add compatibility with per-model reports, detected schema, requested and effective mode, eligible and active tasks, training run, preprocessing and drift. Active anomaly runs include n, flagged, threshold and top rows sorted by score then ID. Supported ranking groups are pinned to the run. Runs after version zero add `reviewed` with the version and its counts of approved links and excluded retries. |
| POST `/runs/{run_id}/scenarios` | Records supported raw margins after deterministic analysis. GET findings exposes rank_score on scored pairs. |
| GET `/runs/{run_id}/anomaly/{index}` | Zero-based index into that run’s anomaly list. Returns version, values, base, effects, output in path-length units and anomaly score. |
| GET `/runs/{run_id}/explanation?payment=…&order=…` | Existing pinned pair explanation on the relative tree-sum scale. Both explanation APIs reject absent scores or archived runs with 404 and unavailable matching artifacts with 409. |

The operator supplies `domain` as `receipts`, `other` or `unknown` (default), `unit` as `rupees` (default and only accepted unit), and `mode` as `auto` (default), `rules` or `hybrid`. Mappings use canonical field names as keys and source headers as values within orders and payments. Changing settings requires another preview. The server rejects unknown top-level fields. The request limit is 4,500,000 bytes plus the independent [file limits](guide.md#import-local-csv-files). The Compose API disables access logging and the database client hides bound parameters. Do not use identifying data in a shared installation.

Existing reports keep their stored versions even if the optional exports change.

## Receipt model requirements

The local application can use Isolation Forest to score captures and XGBoost to rank eligible orders. Compatibility checks establish whether the inputs meet the model contract. Accuracy on a new store requires independent labels. GraphSAGE and runtime predictors remain offline.

- Orders require `order_id, merchant_id, amount, currency, city, ordered_at`. Payments require `payment_id, merchant_id, amount, currency, transaction_reference, captured_at`. ML also requires the payment `order_id` column. A blank link represents an observed missing relationship. Omitting the column leaves the analysis on rules.
- Each source field maps at most once. IDs are case-sensitive strings. Duplicate primary IDs fail validation. Keys group and join observations. Merchant, city, customer and order codes never become arbitrary ordinal categories.
- Both files use positive INR rupees with up to two decimals. Decimal conversion produces integer paise. A declared minor unit or mapped minor-unit header fails validation. Ambiguous numbers cannot establish a unit by themselves. Check the source before confirming. No currency conversion or inferred rounding.
- Offset-aware ISO timestamps are normalized to UTC. Exact minute granularity is required for the receipt models. Precise sub-minute timestamps remain valid for rules. Malformed times fail validation. Rows sharing a minute form one batch.
- Confirm one full capture per order. Mixed currencies, installments, refunds and unrelated domains cannot use the receipt models. Applying receipt rules to a different business process also invalidates their interpretation.
- Require a profiled import and at least 30 captures. Every report repeats these checks on its own version. An approved link replaces the blank one and an excluded retry disappears, so a corrected version is scored as if the file had been right from the start. Corrections never train a model. Withhold both models if over half the values fall outside training log-amount support or over half the captures lack a link to an existing same-merchant order in the allowed window. Individual mismatches, retries and unknown links stay visible. Review warnings even on eligible datasets.

### Feature order

[Shared training code](../apps/api/neurodb/receipt_features.py) builds finite numerical vectors. Validation and the offline exporter check field order. The API uses preprocessing `research-v1/receipt-minute-v1` and numeric bundle format `csv-inference-v1`. Natural logarithms use `log1p`.

| Forest input in training order | Definition before StandardScaler |
| --- | --- |
| log_amount | log1p of observed paise |
| missing_link | 1 for a blank link, otherwise 0 |
| lag_minutes | Minutes from the referenced visible order to capture. The training representation uses 0 with unknown_lag for absent or future orders. |
| unknown_lag | 1 when no past or simultaneous linked order is visible |
| price_disagreement | 1 when a visible linked order differs in price or merchant |
| same_reference | 1 when the merchant reference occurs more than once through the current minute, including same-minute peers |
| prior_merchant | log1p of preceding captures for the merchant |
| recent_30m | Count in the preceding 30 minutes, excluding the current minute |
| prior_price | log1p of preceding captures at this merchant and amount |

Use the saved training mean and scale, then float32 tree inputs. The 128-tree score is `2^(-mean_path_length / normalizer)` using training sample size and expected leaf corrections. Negative SHAP effects shorten path length and raise the score. The review cutoff is the training 95th percentile, inclusive. A flag asks for inspection.

| XGBoost input in training order | Definition | Checked support |
| --- | --- | --- |
| lag_minutes | Minutes from candidate order to capture | 0–30 |
| candidate_count | Complete comparison size | 2–4 |
| minutes_after_nearest | Lag minus minimum lag | 0–24 |
| spread_minutes | Maximum lag minus minimum lag | 0–24 |
| order_hour | UTC order hour | 0–23 |
| log_paise | log1p of observed paise | ₹199–₹1,299 before transformation |

[Pair features](../apps/api/neurodb/ranking.py) use float32 split inputs. Compare the as-of training candidate set with the complete DataDNA set after reservations and retry handling, then recheck IDs when recording findings. Any discrepancy or unsupported feature skips the entire group. Tree sums omit the constant intercept. SHAP explains the same relative margin with the base adjusted. A higher margin orders a candidate ahead of a lower one. A tie stays a tie.

### Drift checks

The [drift module](../apps/api/neurodb/drift.py) compares imports with aggregate summaries of the synthetic training split. Each comparison needs at least 30 observations on each side. With fewer observations, the gap remains unverified. A small number of eligible pairs can still receive ranking advice with a warning if the capture and model requirements pass.

| Population | Summary and gap | Review at or above |
| --- | --- | --- |
| Nine forest inputs and numerical pair features | Maximum absolute empirical CDF difference at the training minimum, deciles and maximum, with ties collapsed | 0.25 |
| Pair order hour | Half the sum of absolute frequency differences over 24 UTC hours | 0.25 |
| Merchant concentration, reused references, exact retries and six-hour UTC shares | Absolute difference in shares | 0.15 |
| Captures per active UTC day | Absolute difference divided by the training value | 0.50 |

A warning asks the operator to inspect the distribution shift. The sampled CDF can miss changes between cut points. These thresholds give no estimate of prediction accuracy. For setup, see [exporting the saved models](reproduction.md#explain-the-saved-models).
