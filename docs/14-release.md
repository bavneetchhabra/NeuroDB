# NeuroDB · Local release and audit

## Run it

Extract the source ZIP and open its NeuroDB directory, or use the repository root. Install Python 3.12 or newer, Make, Node.js 24, npm and Docker with Compose. Start Docker. Use Chrome for the optional browser tests. Initial setup needs the network to obtain dependencies. The classroom demonstration then runs on loopback.

```sh
make setup
make test
make demo
```

Open [the dashboard](http://127.0.0.1:8000/). Use **Campus Store**, **City total** and **Pune**. To practice without Docker, run `python3 starter/demo.py`. It independently computes the teaching result. Use `make reset` to create a new fixture if the current one has already been reviewed. Select that new version-zero dataset in the workspace. Stop with `make down` and restart with `make up`. Keep the generated .env with its volume and out of shared archives.

The source includes the teaching fixtures, project code, versioned specifications and reproducibility instructions. It excludes downloaded datasets, assigned test labels, model checkpoints, caches, run exports and local credentials. A fresh installation shows rule-based suggestions and pending research. Rebuild optional evidence following the [research steps](../README.md#research-datasets). The machine used for research had Python 3.13.9 and CPU PyTorch. Use the exact research requirements in a separate environment. Nothing is sent to a hosted model.

## Three-minute presentation

Prepare a fresh teaching case, a synthetic 10,000-order dataset from `make generate ORDERS=10000`, and the ignored local credentials. Use the local evidence PDF when a research build is unavailable. Keep credentials off the projector. The student can present the case without committing any change by stopping at the proposal preview.

| Time | Action and narration |
|---|---|
| 0–26 s | Open the report and SQL preview. “Pune shows ₹10,000. This inner join omitted two captures worth ₹1,600. We need evidence to tell which city they belong to.” |
| 26–46 s | Analyze payments, find the repeated provider reference, then start Challenge. “Four assignments satisfy the rules. Which receipt would you inspect first?” |
| 46–78 s | Choose P2, examine both worlds and replay with P3. “Both orders for P2 are in Pune. P3 can move ₹600 between cities. The demo slip puts it in Pune. A city total can be exact while another order is still unknown.” |
| 78–111 s | Back to report → Review → P3 → Approve → O4. On a disposable teaching dataset, supply a synthetic reference, reason and reviewer credential. Open Timeline, compare and restore the base version. “The joined amount becomes ₹10,600. P2 still lacks a stored link. That explains the difference from the conditional ₹11,600.” |
| 111–134 s | Select the generated dataset and QueryMind. Start the fixed trial with the operator credential. Explain equal rows, read p95, insert overhead and index size. Show a completed result if a trial needs more time. |
| 134–180 s | Research → Blind evaluation. Change one check to three. Compare F1 and receipt ranking, open two worlds, then the report. “Guaranteed reduction won with one check. It got stuck on 24 cases where no first check was certain to help.” |

### A failure worth showing

Two payments share three possible orders and only one order belongs to the target city. The first receipt might point to an order elsewhere, leaving both city totals possible. Neither first check guarantees progress. The policy abstains. A less conservative strategy can resolve the city in two steps. In the [held-out results](13-blind-evidence.md), guaranteed reduction removed 79.49% of width at a three-check budget, while largest-first reached 100%. This finding motivates multi-step decision making. The current rule optimizes the worst case after one check.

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

This conceptual diagram omits composite keys. Dataset membership is enforced by PostgreSQL and rechecked in review transactions. Read [the system protocol](02-system.md) and [interfaces](04-interfaces.md) for lock order, role boundaries, evidence and unresolved states.

## Acceptance audit · 24 December 2026

The local command logs live under ignored `artifacts/s10/`. The release rehearsal started with a Git archive of eb77386, new credentials, a fresh Compose project and independent volumes. No local model or research files were present during setup, initial browser testing or the first lab trials. Subsequent regression checks exercised the model-enabled app and corrected API and phone layout. The timing worker always used the lab database.

| Gates | Evidence and outcome |
|---|---|
| T01–T05 | make setup, make test and make demo. Empty migration, repeat seed, cross-dataset isolation, half-open UTC intervals and input rejection passed. The API suite checks all 17 operations on 14 paths, success and error response references, request bodies, required fields and auth declarations. See setup.log, test.log, demo.log and final.log. |
| T06–T12, T28–T29 | Portable and database tests in final.log. Duplicate rules, conflicts, collision-free enumeration, incomplete search, outside-city candidates, fixture parity, zero impact, O4 and O5, contradiction and unreadable evidence passed. |
| T13–T17, T30 | Real competing transactions, replay, conflict, injected audit failure, rollback, restore, permissions and historical reads passed. The old run remains ₹10,000 after approval. See final.log and review.log. |
| T18–T21 | make benchmark, make lab-browser and database tests. Rejected unsafe targets, mismatched rows, timeout and cancellation. A broken browser poll was retried and a live rerun cancelled. Q1, Q2 and Q3 each used 30 read pairs and kept baseline in the initial rehearsal. See benchmark.log and lab-final.log. |
| T22–T24 | browser.log exercises the no-model fallback. make graph-check, make train-replay, make graph-replay and make graph-audit reproduced 19 classical fits, six GraphSAGE histories and selected checkpoints. Feature order, masked edges and opaque ID permutations passed. See graph-check.log, train-replay.log, graph-replay.log, graph-audit.log and leakage.log. |
| T25–T27 | make browser and make review-browser. Hidden choices, zero review side effects, JSON, CSV, printable evidence, keyboard navigation, stale head and lost-response recovery passed. Checked Chrome at 1440×900, 768×1024 and 390×844, including mobile selection, report → challenge → review and timeline restore. See full-browser.log, review.log and the S09 PDF. |
| T31–T35 | Portable source checks, six optional SALT checks, all-seed PostgreSQL staging with rollback, observed-only projections and make research-audit passed. Recomputed dashboard metrics and checked all 120 reserved median labels against the measured source logs. See salt.log, postgres.log, live-audit.log and the [S09 protocol](13-blind-evidence.md). |

The mobile lab caption inherited a single-line table style and pushed the last column outside its panel. Fixed layout, wrapping and a browser assertion now keep every timing cell visible. The health and dataset operation names were aligned with OpenAPI and job metrics made explicitly required in the contract. Screenshots are in the S05, S07, S08, S09 and rehearsal S06 artifact folders. The six palette reloads on desktop recorded minimum intro contrast above 7.5. Lens tests measured changed text beneath the lens and zero changes in the outside sample at all three widths. The live visual reference was unavailable to the reader during release review. Previously saved S02 frames supplied the comparison. The phone lens starts above the title to keep both actions clear.

## Packaging and limits

Run `make release` in a clean Git checkout. The packager reads the committed tree, checks filenames, text formats, obvious credential patterns, the blank environment sample and the empty metrics contract, then creates a source ZIP and SHA-256 file under artifacts/s10. It embeds a REVISION marker for offline provenance. Check the digest from that directory with `shasum -a 256 -c <file>.sha256`. The demo receipt file and independent teaching oracle are intentional synthetic inputs. No original research rows or private evaluation cases belong in a distribution.

[Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) identifies CC BY-NC-SA 4.0. The [RelBench license register](https://huggingface.co/datasets/stanford-star/relbench-v1) lists Ergast rel-f1 under CC BY-NC-SA 3.0. [SAP SALT](https://huggingface.co/datasets/SAP/SALT) requires publisher access and lists CC BY-NC-SA 4.0 on its dataset card. Its repository has separate terms. Respect the original access conditions and [source-specific restrictions](10-datasets.md). No gated downloads or weights are included.

Only local Chrome and the tested Docker environment were exercised. Automated accessibility scans supplement keyboard and visual checks. They cannot establish every assistive technology, real phone or browser combination. Measurements depend on the machine, small-case distribution, matching assumptions and seeded corruption. The application supports three query templates, bounded enumeration and local roles. No production payment integration or deployment is included.

## CV bullets

- Built a versioned PostgreSQL and FastAPI reporting application with a React interface, read-only evidence export and transactional review, tested across 17 API operations.
- Evaluated four receipt-selection policies on 117 ambiguous synthetic cases. One-check worst-case reduction removed 70.85% of interval width on average versus 51.46% for random.
- Compared XGBoost and CPU GraphSAGE on fixed candidate sets and evaluated runtime prediction on 120 reserved PostgreSQL measurements across four sources.
