# 03 · Algorithms and worked example

## A. What the system knows
The fixture has a single reporting day. Amounts below are in rupees. Internally multiply by 100 and use integers. The synthetic provider issues one capture per (merchant, reference). An exact retry has the same reference, timestamp, order ID and amount. The fixture has two pairs of equally priced orders.

| Payment | Amount | Observed link | Eligible orders | Interpretation |
|---|---:|---|---|---|
| P1 | 10,000 | O1 | O1, Pune | fixed |
| P2 | 1,000 | missing | O2 or O3, both Pune | order identity uncertain, city fixed |
| P3 | 600 | missing | O4 Pune or O5 Bengaluru | changes the city total |
| P4 | 400 | O6 | O6 Bengaluru | first copy of A4 |
| P5 | 400 | O6 | O6 Bengaluru | exact retry of P4 |

Raw sum 12,400. The observed join reports Pune 10,000 and Bengaluru 800, dropping 1,600 but double counting 400. After previewing the exclusion of P5, counted captures should sum to 12,000 if every genuine capture can be linked. The four feasible worlds are as follows.

| P2 | P3 | Pune | Bengaluru | Combined |
|---|---|---:|---:|---:|
| O2 | O4 | 11,600 | 400 | 12,000 |
| O2 | O5 | 11,000 | 1,000 | 12,000 |
| O3 | O4 | 11,600 | 400 | 12,000 |
| O3 | O5 | 11,000 | 1,000 | 12,000 |

These are conditional possibilities. A range does not imply all intermediate values are possible. Confidence and verified facts must look different on screen. Verifying P3 → O4 settles Pune under the rules, while P2 remains unresolved. If a reviewer approves only P3 → O4, the stored join for Pune becomes 10,600. Its conditional total remains 11,600. Approving P2 → O2 makes the stored join 11,600. Excluding P5 fixes Bengaluru. All three changes need their own evidence and current-version review.

## B. DataDNA
1. Compute unjoined totals and join coverage before filtering the report by city. Keep unmatched payments potentially relevant even if the join omitted them.
2. Group by merchant and provider reference. Consider exact matches on time, amount and observed order as repeated copies under the fixture contract. Retain the smallest stable ID in a preview and flag all later copies. A shared reference with conflicting evidence blocks the affected case. Mere price equality is insufficient.
3. Detect null links, unknown targets, merchant/amount mismatches, payments outside the allowed window, duplicate assignments and syntactically valid but suspicious links. Flag structural conflicts for review. If a valid-looking swap satisfies all rules, use model suggestions only and report uncertainty. Version one exact enumeration handles missing links and exact retries. Route other conflicts to manual review without claiming a bound.
4. On larger samples add Isolation Forest scores on visible features. Keep a deterministic reason for each rule. Outliers get a ranked badge and no automatic edit.

## C. ProofDB
Use the complete eligible order pool for the case, including orders up to 30 minutes before the beginning of a report. Resolve conflicts before projecting the selected report. For each missing link require equal merchant and amount, time difference in [0,30] minutes, and no other fixed payment using that order. Store the full candidate set, including ties. Show the exact reason each candidate survived. Never filter by the requested city. Keep display top-k separate from solver input.

A feasible assignment maps each genuine payment to exactly one eligible order. No two genuine payments may share an order. An unused order is allowed. Compute connected components of the payment/order graph, including shared candidate targets. Pin all known assignments first. In the starter, enumerate the product of candidate lists and reject collisions. Complexity grows as the product of list sizes. For the service, search each connected component smallest-list first and prune used orders. A single missing candidate, infeasible component, unresolved conflict, time budget exhaustion or unsupported payment invalidates a complete case claim.

**Limits.** For the exact classroom mode use at most 256 candidate combinations per connected component before pruning, at most 20 ambiguous payments in one case and a two-second configurable analysis deadline. Mark over-limit cases and avoid unqualified bounds. On larger workloads use sampled small cases. A ranked best guess can still be shown separately as exploratory. Dynamic programming or min-cost flow is a later option for additive one-to-one bounds.

## D. Decision engine and One Receipt Challenge
For Q1 only, compute the minimum and maximum Pune sum across feasible assignments, including all fixed rows once. For independent components the total extrema equal the fixed contribution plus each component's extrema. Keep one witness mapping for each endpoint. For Q2 show per-city bounds only when complete and make clear that minima across cities can come from different worlds. For Q3 show definite and possible ledger entries in the exact mode. Do not sum independently selected extrema into a grand total.

Let W be the largest feasible Q1 result minus the smallest. For payment i, group feasible scenarios by its candidate order. Compute W for each nonempty group. The score is

    guaranteed reduction(i) = W(all worlds) - max W(worlds with i fixed to each possible answer)

For independent components compute the reduction locally, since the other widths cancel. Prefer the highest positive score. Break ties by ID. If no single check can help, say so. Offer manual investigation or a second-step experiment. If a receipt contradicts the assumed pool or cannot be read, keep the case unresolved. This assumes an accurate answer and does not optimize an entire sequence of questions.

P2 scores 0. P3 scores 600 rupees. Show the **two-world explanation** by keeping P2 → O2 fixed and changing only P3. Let the visitor choose P2 or P3 first. Compare their remaining range against the suggested choice from the same frozen state, same receipt truth and same budget. Replays do not create approved branches. Add a larger blind mode with shuffled IDs, cities and amounts.

## E. QueryMind
Use the approved or explicitly selected data version. Only three application-owned SELECT templates may run. A plain EXPLAIN (FORMAT JSON) supplies estimates. Parse total cost, estimated rows, plan width, tree depth, joins, scans, sorts and node counts. Cost units do not represent milliseconds. Keep the initial estimator simple, then test learned runtime prediction using only pre-execution features.

For Q1/Q2 test the single fixed index candidate (dataset_id, captured_at) on capture. For Q3 test (dataset_id, merchant, captured_at). On a disposable copy build the real index, refresh statistics and record the new plan. No synthetic speedup. A sequential scan on a small table may be faster. Hypothetical indexes can be tried later for screening.

1. Use identical data, statistics preparation, server settings and parameters. Fix random seed and record machine details. Prevent simultaneous benchmark jobs on a shared lab.
2. Compare complete result multisets including duplicates, nulls and integer values. Compare ordered sequences where the report requires order. If mismatched, flag invalid and block the recommendation even if faster.
3. Exclude two warm-ups per variant. For the final report use 30 measured pairs on the same machine, swapping execution order AB then BA on two equivalent lab copies. Time with a monotonic clock until all rows are fetched. Label this warm client elapsed time. Use EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) separately for plan evidence on the isolated read workload. Do not mix instrumented timing with elapsed readings.
4. Record median, nearest-rank p95 (sorted index ceil(.95*n)-1), sample size, index size, build time and separate repeated seeded insert timings on disposable copies. Run a placebo workload too. Preserve failures and timeouts.
5. Suggested configurable demo criterion: equal output, median gain at least 10%, p95 deterioration no more than 5%, write slowdown at most 15% and added storage at most 50 MiB. Mark missing measurements inconclusive. Gain = 100 × (baseline - candidate) / baseline. Skip invalid nonpositive baselines. Present thresholds as design choices. Show the actual measurements even if the index loses.

## S06.5 · [Dataset integration](10-datasets.md)

The INR, unique capture and 30-minute assumptions apply to compatible synthetic data. Olist supports multiple payments per order. SAP SALT and RelBench require their own tasks. Keep learned score comparisons within compatible cohorts. Use real isolated PostgreSQL trials for every runtime label.
