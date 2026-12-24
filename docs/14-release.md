# NeuroDB · Local release and audit

## Run it

Extract the source ZIP and open its NeuroDB directory, or use the repository root. Install Python 3.12 or newer, Make, Node.js 24, npm and Docker with Compose. Start Docker. Use Chrome for the optional browser tests. Initial setup needs the network to obtain dependencies. The classroom demonstration then runs on loopback.

```sh
make setup
make test
make demo
```

Open [the dashboard](http://127.0.0.1:8000/). Use **Campus Store**, **City total** and **Pune**. To practice without Docker, run `python3 starter/demo.py`. It independently computes the teaching result. Use `make reset` to create a new fixture if the current one has already been reviewed. Select that new version-zero dataset in the workspace. Stop with `make down` and restart with `make up`. Keep the generated .env with its volume and out of shared archives.

The source includes the teaching fixtures, project code, versioned specifications and reproducibility instructions. It excludes downloaded datasets, assigned test labels, model checkpoints, caches, run exports and local credentials. A fresh installation shows rule-based suggestions and pending research. Rebuild optional evidence following the [research steps](reproduction.md#research-datasets). The machine used for research had Python 3.13.9 and CPU PyTorch. Use the exact research requirements in a separate environment. Nothing is sent to a hosted model.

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

The [acceptance criteria](07-quality.md) define 35 gates. The checks below passed on the local Mac. Run `make test` for the portable and PostgreSQL tests, then use the additional commands listed below. The initial rehearsal used a clean archive, fresh credentials, an independent Compose project and empty volumes. The classroom app ran with no model files. The second pass also checked the populated dashboard. A clean install cannot reproduce private research results without the authorized inputs.

### Evidence by gate

The paths below are relative to the project. Short log names refer to the ignored directory `artifacts/s10/audit-0824/`. The first rehearsal and the two training replay logs remain one level above it. Test files in the table live in `tests/` or `apps/api/`. The API suite invokes the report, analysis, challenge and review assertions as part of the same database test. The database suite has seven tests and verifies the contract for 17 OpenAPI operations across 14 paths.

| Gate | Verified outcome | Test or command and local log |
|---|---|---|
| T01 | Independent miniature runs without PostgreSQL | `test_demo.py` · pg.log |
| T02 | Empty migration and two seeds produced one dataset, one base version, six orders and five captures | `test_database.py` · pg.log |
| T03 | Reused IDs stayed within their dataset | `test_reports.py` and `test_database.py` · pg.log |
| T04 | UTC midnight included at start and excluded at end | `test_reports.py` · pg.log |
| T05 | Unsupported template, invalid parameters and unknown city rejected with 422 | `test_reports.py` · pg.log |
| T06 | Equal amounts with different references retained | `test_proof.py` · pg.log |
| T07 | Conflicting references flagged for a human | `test_proof.py` · pg.log |
| T08 | PostgreSQL and the independent starter agreed on four worlds at ₹12,000 each | `test_analysis.py` · pg.log |
| T09 | Fixed assignments respected and no repeated order | `test_proof.py` · pg.log |
| T10 | Empty or incomplete search withheld precise bounds | `test_proof.py` · pg.log |
| T11 | P2 guaranteed ₹0 and P3 guaranteed ₹600 without a persistent decision | `test_challenge.py` · pg.log |
| T12 | O4 gave ₹11,600 and O5 gave ₹11,000 for Pune | `test_challenge.py` · pg.log |
| T13 | Two waiting sessions yielded one commit and a stale-head 409 | `test_review.py` · pg.log |
| T14 | Identical request replayed once, changed body conflicted | `test_review.py` · pg.log |
| T15 | Injected audit failure rolled back the version, override, event and head | `test_review.py` · pg.log |
| T16 | v4 restored v0 and v5 restored v3 with original history intact | `test_review.py` · pg.log |
| T17 | Missing and invalid tokens received 401 and the wrong role received 403 | `test_review.py` · pg.log |
| T18 | Main database and unmarked lab targets refused | `test_lab.py` · pg.log |
| T19 | Changed rows with unchanged totals failed the comparison | `test_lab.py` and `test_querymind.py` · pg.log |
| T20 | Slower, missing and high-overhead trials withheld a recommendation | `test_querymind.py` and `make benchmark` · pg.log and benchmark.log |
| T21 | Timeout and cancellation ended the job. Browser recovered from a lost poll and cancelled a rerun | `test_lab.py` and `make lab-browser` · pg.log and lab.log |
| T22 | Missing or invalid models left the rule-based workflow usable | `test_baselines.py` and clean `make browser` · pg.log and browser.log |
| T23 | Target, reverse and future edges masked. Scrambled identifiers did not change predictions | `make graph-check`, `make graph-audit`, `python -m experiments.leakage` · graph-check.log, graph-audit.log and leakage.log |
| T24 | Repeated seeds preserved split membership and observed projections. Replays matched 19 classical fits and six graph histories | `test_cohorts.py`, `make train-replay` and `make graph-replay` · pg.log, ../train-replay.log and ../graph-replay.log |
| T25 | No premature answer or change to the review state on either blind seed | `test_challenge.py`, `test_blind.py` and `make browser` · pg.log and model-browser.log |
| T26 | UI amounts, units, versions and assumptions matched exports. HTML, CSV, JSON and printable evidence checked | `make evidence` and `make browser` · evidence.log and model-browser.log |
| T27 | Keyboard review, phone controls, retry after outage and lost response replay passed | `make browser` and `make review-browser` · model-browser.log and review.log |
| T28 | Plausible assignments outside the requested city retained | `test_proof.py` · pg.log |
| T29 | Partial capture and contradictory receipts routed for manual review | `test_proof.py` · pg.log |
| T30 | Pinned v0 stayed ₹10,000 while v1 reported ₹10,600 | `test_review.py` · pg.log |
| T31 | Changed inputs rejected and gated access respected | `test_sources.py`, `test_cohorts.py` and `experiments.test_salt` · pg.log and salt.log |
| T32 | Invalid keys, amounts, orphans and timestamps rejected or counted | `test_cohorts.py` and `test_sources.py` · pg.log |
| T33 | Grouped splits and masked siblings checked across the three seeds | `test_cohorts.py` and `python -m experiments.leakage` · pg.log and leakage.log |
| T34 | Temporary staging matched row and missing-link counts, then rolled back. Browser bundle checked for private inputs | `python -m experiments.check_postgres --all-seeds` and `make research-audit` · postgres.log and evidence.log |
| T35 | Profiles, eligible sources, histories and metrics traced to logs including 120 reserved runtime medians | `test_cohorts.py` and `make evidence` · pg.log and evidence.log |

Run the optional Python modules using `.venv-research/bin/python` after [research setup](reproduction.md#research-datasets). Use `-m unittest -v experiments.test_salt` for the six importer checks. Replay the existing [blind evaluation](13-blind-evidence.md) with `make evidence`. Changing the selected models requires an independent future test cohort.

### What changed after testing

- The health and dataset operation names now match the OpenAPI contract. Job metrics are explicitly required. The mobile lab caption wraps and the browser suite checks that the final column stays visible.
- The phone **Menu** opens a translucent drawer. It shares the three reports and five tools with the desktop sidebar. Touch dismissal, Escape, focus return, rotation and keyboard selection are covered. The review suite tests defer, reject, approve, compare and restore on disposable data.
- Chrome loaded the [live reference](https://liquid-liquid-glass-landing-page-with-real-refract-v1.21st.app/). We compared the opening frame, dragged its lens, switched to Ocean and inspected its translucent preview. NeuroDB keeps the phone lens above the heading to leave both actions clear. Its denser tables sit on quieter panels. See reference.log and reference-*.jpg, plus the S05 to S09 screenshots under `artifacts/`.
- At 1440×900, 768×1024 and 390×844 the lens changed 5,783, 3,208 and 2,102 sampled heading pixels respectively. The outside sample stayed unchanged. All six palettes persisted on reload at each size. The Ocean tablet intro initially measured 4.15:1. Darker text and a fainter decorative ring brought it to 8.26:1. The lowest measured intro contrast after the fix was 5.60:1 on Forest at tablet width. These samples cover intro body text. Keyboard, reduced-motion, fallback and automated accessibility checks complement them.
- Each QueryMind trial on 10,000 synthetic orders used 30 paired reads per template. In the recheck, Q1 and Q2 qualified for consideration. Q3 reduced median read time by 27.08% but increased insert cost by 26.32%, above the 15% limit. The worker kept the baseline. No index was deployed.

## Engineering and viva review · 24 December 2026

The review used source revision `22536bea` as its starting point. Reproduction logs are in the local directory `artifacts/s10/review-22536bea/`. The negative tests use invented fixtures. All reported model and timing results below come from recorded runs.

| Finding | Correction and verification |
|---|---|
| A changed variant, group metadata or write cost could pass the reserved timing audit when the median still matched. An invalid SQL comparison could also pass if the file digest matched. | Validate each original record, recompute its paired statistics and index decision, require both layouts and compare the source, group, template, seed, gain, write loss, size and median. Check that each eligible S07 runtime source contributed all three seeds. See `tests/test_evidence_integrity.py` and `evidence-final.log`. |
| Empty checksum lists could pass a loop over zero files. Unexpected fields in timing predictions could reach JSON. | Require the core files for each stage and check their digests. Use explicit public fields for the manifest, trial and predictor records. The existing run's HTML, CSV, JSON and selection still matched byte for byte in `matched-final.log`. |
| A file ignored by Git could still be copied by the web build. | The Vite configuration checks the public directory at startup. The two isolated tests in `apps/web/public-checks.mjs` cover a dummy model, missing or stale reports, an extra labels file and valid builds. The audit also compares the actual delivered reports with the logs. |

### Claims a candidate can defend

- **Receipt choice.** The 70.85% result is mean width removed after one check over 117 initially ambiguous synthetic cases. It is not an accuracy score. All scored intervals contained the true total. The conservative policy stopped on 24 collisions and lost to largest-first at the three-check budget.
- **Model selection.** On 256 synthetic receipt masks, GraphSAGE had higher held-out mean reciprocal rank than nearest time (0.7370 versus 0.7347) but slightly lower first-choice accuracy (48.25% versus 48.44%). The small difference does not establish general superiority. The recent-team baseline also edged XGBoost on RelBench F1. The validation choices stayed fixed.
- **Query performance.** The held-out comparison had 60 paired configurations and 120 medians, with 50 faster indexed reads and 10 slower ones. In the separate 10,000-order review run, every template returned identical rows across layouts. Q1 qualified for consideration. Q2 gained 9.12% on the median and lost 19.19% at p95. Q3 read 25.83% faster but writes took 21.68% longer. Both kept the baseline. See `claims.log` and `benchmark.log`.
- **Reproducibility.** The 19 classical fits and six graph fits reproduced the stored validation results. The leakage checks scramble identifiers and row order and test masks, reverse edges and time cutoffs. They cover the tested transformations. Real records can recur across seeds, so the three seeds do not constitute independent external populations.

Checksums detect differences relative to the saved manifests. An independent copy of the approved evidence remains important because a person with write access to both a file and its local manifest could replace both. Build checks examine files present at startup. Keep sensitive files out of the web tree throughout development.

## Packaging and limits

Run `make release` in a clean Git checkout. The packager reads the committed tree, checks approved directories and file types, compares content against local credential values, rejects known export headers, database dumps and credential patterns, verifies the blank environment sample and the header-only metrics contract, then creates a source ZIP and SHA-256 file under artifacts/s10. Two reviewed screenshots from the synthetic classroom demo are pinned by SHA-256 in `infra/release.py`. Unknown or altered images fail packaging. It also checks for the eight evidence modules listed in `infra/release.py` and names any missing files before writing the ZIP. It embeds a REVISION marker for offline provenance. Check the digest from that directory with `shasum -a 256 -c <file>.sha256`. These checks catch known formats. Review new files and changes before every release. The demo receipt file and independent teaching oracle are intentional synthetic inputs. No original research rows or private evaluation cases belong in a distribution.

[Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) identifies CC BY-NC-SA 4.0. The [RelBench license register](https://huggingface.co/datasets/stanford-star/relbench-v1) lists Ergast rel-f1 under CC BY-NC-SA 3.0. [SAP SALT](https://huggingface.co/datasets/SAP/SALT) requires publisher access and lists CC BY-NC-SA 4.0 on its dataset card. The [repository license file](https://github.com/SAP-samples/salt/blob/main/LICENSE) says CC BY-NC 4.0. Keep the card and repository terms distinct. Respect the original access conditions and [source-specific restrictions](10-datasets.md). No gated downloads or weights are included.

Only local Chrome and the tested Docker environment were exercised. Automated accessibility scans supplement keyboard and visual checks. They cannot establish every assistive technology, real phone or browser combination. Measurements depend on the machine, small-case distribution, matching assumptions and seeded corruption. The application supports three query templates, bounded enumeration and local roles. No production payment integration or deployment is included.

## CV bullets

- Built a versioned PostgreSQL and FastAPI reporting application with a React interface, read-only evidence export and transactional review, tested across 17 API operations.
- Evaluated four receipt-selection policies on 117 ambiguous synthetic cases. One-check worst-case reduction removed 70.85% of interval width on average versus 51.46% for random.
- Compared XGBoost and CPU GraphSAGE on fixed candidate sets and evaluated runtime prediction on 120 reserved PostgreSQL measurements across four sources.
