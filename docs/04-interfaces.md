# 04 · API and states

The proposed OpenAPI 3.1 document in contracts/openapi.json defines the target, independent of the current starter. Begin with the endpoints in each milestone. Compare the implemented FastAPI schema with the contract using semantic assertions on paths, types and required fields. API path prefix is /api/v1. Use ordinary JSON with snake_case, ISO 8601 UTC instants, UUIDs for resources and integer paise for money. Pagination uses limit and offset, up to 100 per response for list endpoints.

| Verb and path | Task | Scope |
|---|---|---|
| GET /health | Verify DB and migration readiness | S01 |
| GET /datasets | List synthetic snapshot IDs and heads | S01 |
| GET /runs?dataset_id=… | Selectable cities and merchants from this dataset and read-only SQL by template | S02 |
| POST /runs | Select Q1, Q2 or Q3, dataset and version | S02 |
| GET /runs/{run_id} | Observed result, diagnostics, conditional answer and model flags | S02–S04 |
| POST /runs/{run_id}/scenarios | Analyze a pinned report once and return the first requested page | S03 |
| GET /runs/{run_id}/scenarios | Page through complete mappings or inspect the reason for an incomplete search | S03 |
| GET /runs/{run_id}/findings | Payment evidence, reason codes and every eligible order | S03 |
| GET /runs/{run_id}/challenge | Start a Q1 challenge with neutral payment IDs and amounts | S04 |
| POST /runs/{run_id}/challenge | Preview one supplied receipt or reveal one synthetic demo receipt | S04 |
| POST /runs/{run_id}/review | Append an authorized decision on a current finding | S05 |
| GET /datasets/{dataset_id}/history | Versions and review history | S05 |
| POST /datasets/{dataset_id}/restore | Restore a prior version as a new head | S05 |
| POST /runs/{run_id}/benchmarks | Enqueue one allowlisted variant | S06 |
| GET /benchmarks/{job_id} | Fetch progress and measured result | S06 |
| POST /benchmarks/{job_id}/cancel | Request safe stop between iterations | S06 |
| GET /runs/{run_id}/evidence | Download reproducible JSON evidence | S09 |

### Validation
For Q1 require city. Q2 takes no city or merchant. Q3 requires merchant. Reject unused fields, unknown IDs, inverted intervals or spans beyond 31 days. Start inclusive, end exclusive. The default teaching case spans 2026-11-12T00:00:00Z to 2026-11-13T00:00:00Z. Only allow templates and variants supported for the chosen dataset. Monetary displays are formatted once in the UI. In the web version stay within safe integer JSON ranges or reject the input. The prototype golden JSON uses the shorter starter names documented below.

### S02 report scope
The report catalog lists cities by earliest order and merchants by name. The browser selects the first available value and the teaching interval. Only a POST creates a run. A GET by run UUID returns its saved result. The observed join, omission counts and run insert share a repeatable-read transaction. Q1 and Q2 count missing or broken order links across cities in the interval. Q3 also restricts omissions by merchant. Excluded captures are outside both counts. Q1 returns a zero aggregate when empty. No duplicate removal or inference takes place in S02. Unsupported numeric results return 422.

### S03 evidence and scenarios
POST scenarios takes no input data. It reads the attached version, saves a single analysis and returns the same analysis on retries. Repeat with a new run after changing limits. Before analysis, the run is observed_only and both analysis GETs return 409. Unknown run IDs return 404. After analysis, GET run combines the immutable observed result with its analysis state and conditional summary. The original report_run, raw captures, orders and version remain unchanged.

Findings and scenarios accept limit (default 50, maximum 100) and zero-based offset. Candidate lists within a finding are complete. Each option includes its city, delay in seconds and checks passed. Only after complete search does feasible say whether it appears in any complete assignment. Missing links outside the requested city remain eligible. A payment outside the time interval can constrain a competing order, but only captures inside the report scope contribute to totals.

The response includes coverage before city filtering, retry IDs, connected group sizes and counts. A complete conditional summary supplies a decimal-string scenario_count, assumptions, paired city ranges in paise, Q1 witnesses or Q3 ledger possibilities. Scenario links show missing assignments only. Totals include fixed links exactly once. If the state is unresolved or too_large, scenarios is empty and conditional is absent. See conflicts and findings for the reason. Conflicting references, unrecognized orders, mismatches, swaps and reused assignments require review. The two-second cooperative computation budget includes time spent reading the case. It is separate from HTTP transit and evidence storage time.

### S04 One Receipt Challenge

Both methods require a pinned Q1 run. The service uses its saved analysis when available and otherwise computes the same case in memory. Q2 and Q3 return 409. Omit the seed to play the selected report. Supply the same integer query parameter `?seed=81` to both methods for an independent four-payment practice case. Seeds range from 0 through 2147483647. The practice case has its own city and observed amount.

GET returns only state, reason, city, seed, observed_paise and choices. Each choice contains payment_id and amount_paise. An empty list with complete state means no in-scope payment has multiple feasible orders. Incomplete cases also have empty choices and include a reason.

The client records the choice in memory before POST. The two supported request forms are illustrated below.

```json
{"mode":"demo","payment_id":"P3"}
```

```json
{"mode":"hypothetical","payment_id":"P3","order_id":"O5"}
```

A demo request rejects order_id. The service uses synthetic receipts from `apps/api/neurodb/demo_receipts.json` or, for practice, a repeatable feasible mapping for the seed. A hypothetical answer selects a compatible world that retains as many other demo links as possible. An unreadable or contradictory answer returns unresolved without bounds. An unavailable payment in a complete case returns 422.

On success, before describes the initial range. The two witnesses show its low and high totals with uncertain links and cities. Fixed payments contribute once. Options map each available payment to feasible order IDs and their cities. The visitor and suggested objects each give one receipt, its remaining interval, scenario count, actual reduction, remaining width and guaranteed reduction. Both start from the original case and use one common world. Suggested is null if every guarantee is zero.

The conditional bounds and witnesses describe the visitor’s remaining possibilities. The decision fields conditional.impact_paise and conditional.next_check refer to the original choice. They appear only after selection. No challenge operation creates a run, stores an analysis or changes a version. Starting a city report uses the usual POST runs operation.

### S05 Review and restore

Use a local bearer credential on the two decision POST routes. The server resolves the actor as local-reviewer. The separate operator credential receives 403. Missing and unknown credentials receive 401. The report role cannot insert versions or events. No role, token or arbitrary SQL is accepted in the request body.

Review requires request_id, expected_version, finding_id, action and a nonblank reason. An approval needs an evidence_ref and a feasible order_id for a missing link. Omit order_id for an exact retry, reject or defer. Restore requires request_id, expected_version, a strictly older target_version and a reason. A 409 indicates stale evidence, a stale parent, a closed finding or conflicting request reuse. Reload the selected report after a conflict. For a lost response repeat the original request with the same ID and unchanged fields.

Each event includes the actor, action, UTC time, resulting head_version and details including parent and reason. Reject and defer have no new_version in storage. GET history returns events newest first with X-Head-Version, limit and offset. Compare any two versions using two POST runs with identical parameters except version_no. A proposal previews only the effect of the selected override on the joined report.

### Response semantics
- observed_rows contain the actual fixed query results. Q1 has total_paise. Q2 has city, captures, total_paise. Q3 has payment_id, captured_at, city, amount_paise. For approved versions show the version's true join under a version badge. Missing links remain visible.
- state is observed_only before exact analysis, complete when all modeled assignments were considered, unresolved or too_large otherwise. conditional is absent unless complete. Q1 includes min_paise, max_paise, scenario_count, assumptions and two witnesses. The challenge POST adds next_check (nullable) and impact_paise by payment. Q2 includes per-city intervals. Q3 includes definite and possible rows. Keep count as a decimal string for products beyond safe integer range.
- Map starter observed.Pune to Q1 observed_rows[0].total_paise. Map conditional_ranges.Pune to conditional.min_paise/max_paise. Map starter impact and next_check to their conditional counterparts. Use the fixture to test all four candidate worlds, without returning the hidden correct answer in advance.
- Review actions approve, reject and defer require a current finding. Approval of a missing link requires an eligible order. An exclusion targets the redundant capture only. Both require a human reason and a synthetic evidence reference. Reject and defer cannot supply replacement values. A restore requires an older version and reason. Review response fields contain the resulting head even for no-op actions.
- The default demo uses fixed mock receipts P2 → O2 and P3 → O4 behind the challenge service. A separate supplied-evidence mode can demonstrate O5 as an alternative. Mark a supplied answer as hypothetical. Do not expose offline evaluation labels through any service. Store challenge attempts as a separate log or session state. Every comparison uses the same blind case for both policies.
- Read-only analysis is local. Require a separately configured local reviewer credential for review and restore, and an operator credential for benchmark creation/cancellation. Never accept a role or actor from a request body. Resolve it from server-side configuration. For a classroom demo keep tokens in memory only and use loopback, same-origin requests. Prepare example variable names without actual secrets. Do not expose this service publicly.
- Example of a valid Q1 body, after substituting a dataset ID returned by the API

```json
{"dataset_id":"11111111-1111-4111-8111-111111111111","version_no":0,"template":"Q1","city":"Pune","start_utc":"2026-11-12T00:00:00Z","end_utc":"2026-11-13T00:00:00Z"}
```

### Error envelope and behavior
Return a machine code, short message and request ID. 401 missing/invalid credentials, 403 wrong role, 404 unknown scoped resource, 409 stale head, conflicting request reuse or unavailable action, 422 invalid inputs, 503 unavailable storage or benchmark worker. A feasible-set failure is a valid analytical answer with state unresolved. Treat it separately from system errors. Never log credentials, stack traces in responses or withheld labels. Jobs go queued → running → complete, failed or cancelled. Do not cancel a completed job or reuse its samples for a different run.

## S06.5 · [Dataset integration](10-datasets.md)

The Research screen reads a local aggregate at build time. It contains a seed, train/validation/test sample counts and mask counts by approved source key. No source tables or labels travel through the report API. Keep future training history and performance summaries versioned and linked to experiment IDs.

### S06 job protocol

Send only `{"variant":"idx_capture_time"}` for Q1 or Q2, or `{"variant":"idx_merchant_time"}` for Q3. Both POST operations require the local operator bearer token. The start operation returns 202. The worker obtains the report filters, dataset and version from the saved run. Unknown keys fail validation. A missing worker returns 503. Poll the job GET for state and metrics. Cancellation sets cancel_requested and is checked before each pair and at the terminal update. A terminal job returns 409 on cancellation.

The querymind-v1 evidence includes a phase, paired samples in milliseconds for reads, writes and placebo, nearest-rank p95, equality, limits, bytes, build time, run parameters, machine and plan evidence. Each pair records AB or BA order. Plain estimates and instrumented execution trees are separate. Failure records retain the reason and available samples. A teaching trial cannot recommend an index. A read timeout is five seconds per statement. DDL and insert timeouts are fifteen seconds with a three-second lock timeout.

### S07 scoring

On report creation, model_versions.pair_ranker pins the local score bundle fingerprint when available. The saved report and database column agree. Findings can include a numeric rank_score per candidate. Larger margins rank earlier. A tie leaves both choices tied. The value is an uncalibrated tree sum used only for ordering.

The solver builds its proof first. Scoring reads that proof without changing candidates or feasibility. If the artifact is absent, invalid or changed since the report was created, new analysis uses the rules alone. Scores already saved with a run remain immutable. The browser shows a visible fallback badge.

Research reads an optional build-time aggregate in models.local.json. It exposes fit identifiers, seeds, task and source, counts, fit duration, validation measures and training loss curves. The application can run without this file, XGBoost, scikit-learn or the offline research projections.

### S09 evidence

GET /api/v1/runs/{run_id}/evidence returns the contracted Evidence attachment from a single read-only repeatable-read transaction. It includes the pinned Run, all findings and candidates, only that run’s benchmark jobs at export time, engine revision and assumptions. Amounts use integer paise. Before analysis the findings and assumptions are empty. Missing runs return 404. Export never starts analysis, reveals a hidden receipt or changes review state.

The [Research bundle](13-blind-evidence.md) is separate. Only aggregate evidence and an independent teaching example reach the static site. JSON records source revisions, per-seed measurements, versioned selection, model summaries and units. The measurements CSV uses the contracts/experiments.csv header. Browser print uses the self-contained HTML.
