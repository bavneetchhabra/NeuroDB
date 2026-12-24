# Model validation

[Reproduce the experiments](reproduction.md) · [Dataset provenance](datasets.md) · [Held-out results](evaluation.md)

## Classical baselines

This is the validation report for local run `20261223T183351Z-b129eb3d`. All three cohort seeds were frozen before fitting. The held-out results are reported separately. Sample sizes, timings and scores describe the recorded run. Training on another machine can change the measurements.

### Data boundaries

- Only allowlisted observed projections from cohort-v2 supply model features. Check file hashes against frozen manifests, verify source revisions and split chronology, and hash sealed bytes without decoding test targets during fitting. Event keys join observations to offline supervision. Every encoder, standardizer, threshold reference and model is fitted from training observations only. The 5% review budget sets the validation operating point.
- The separate evaluator uses validation labels for metrics. A training loss can use masked training targets after the candidate pool is built. Unknown targets never enter via reverse edges, related copies or later events. The leakage audit remaps identifiers and shuffles real input rows before comparing every candidate vector and score used by the simple controls.
- Olist supports the common amount experiment and a separate SQL workload. Preserve integer BRL centavos, omit purchase dates and order keys from the model, and keep the synthetic INR model separate. Real datasets repeat under new seeded corruptions. These are repeated experiments on the same underlying records.
- For rel-f1, predict constructor links from earlier visible races. Every race on a given day is scored before updating history. The candidate pool consists of constructors visible in the last 365 days. Driver and constructor keys define joins only. No names, race outcomes or answer columns enter the feature matrix. This is a custom masking experiment.
- For synthetic receipts, use research-v1. Generate the candidate list at payment time from matching observed merchant, price and a lag of zero through 30 minutes. Exclude orders reserved by already visible captures. Never add a missing true answer. The production solver still applies its complete pinned snapshot and collision constraints. Ranking runs after reconstruction and cannot alter a bound.
- The [authorized SALT import](datasets.md#sap-salt) verifies the two training tables, derives one observation per document and records a manifest digest in the local run. QueryMind receives only numeric day offsets and item counts. Treat rel-salt as the same dataset family.

### Validation results

Values below are unweighted means across seeds 42, 73 and 101 for the first five comparisons. For ranking, absent answers receive zero credit and exact ties share expected credit. For detection, ties at the budget boundary receive fractional credit. Average precision summarizes the precision–recall curve. Precision at budget asks how many reviewed examples are genuine injected errors.

| Task | Validation rows or queries by seed | Measure | Control | Learned model |
|---|---|---|---:|---:|
| Synthetic receipt anomalies | 1,658 / 1,692 / 1,643 | Precision at 5% | Rules 80.87% | Isolation Forest 89.60% |
| Synthetic tenfold amount stress | 1,642 / 1,676 / 1,627 | Precision at 5% | Upper whisker 5.54% | Isolation Forest 19.28% |
| Olist tenfold amount stress | 20,775 each | Precision at 5% | Upper whisker 11.47% | Isolation Forest 12.80% |
| Synthetic missing receipts | 82 / 83 / 81 | Top 1 | Nearest time 46.90% | XGBoost 50.34% |
| rel-f1 constructor links | 82 / 78 / 82 | Top 1 | Most recent team 91.08% | XGBoost 91.21% |

The synthetic price catalogue is small. The tenfold stress test is unusually easy there. Olist average precision fell from 0.1685 to 0.1439 even though precision at the chosen review budget increased. The rel-f1 improvement was small and varied by seed. Synthetic receipt MRR rose from 0.7263 to 0.7479 with candidate coverage of 100%. A top choice that succeeds about half the time needs human review.

The structural rule control checks visibly missing links, mismatched amounts or merchants, invalid time gaps and repeated references. It flags the entire repeated-reference group. The common amount control uses a training upper whisker on log amounts. Isolation Forest uses 128 trees and standardized training inputs. Each boosted fit uses 64 rounds, depth four, a learning rate of 0.07 and one CPU thread. The displayed training losses are log loss for pair classification and RMSE on log time for runtime regression.

### QueryMind on synthetic data

The lab recorded 168 paired trials from 56 distinct configurations across three research-v1 snapshots. Each job used 30 alternating pairs after warm-ups, complete result equality, separate JSON plans, a placebo and write samples. Only observed training rows entered the temporary PostgreSQL copies. The grid fixes October Q1/Q2 windows for training and November Q1/Q2 windows for validation. Both index variants and every seed of a parameter set stay together. All Q3 configurations and wide windows remain reserved.

The model table has 216 training and 72 validation rows from 36 and 12 distinct configurations. A single hardware and PostgreSQL setting combination is required. The feature list contains plain planner cost, estimated rows, width, depth, node, join, scan and sort counts, plus the known table sizes. The prediction target is the median warm client elapsed time. No actual-plan statistics, buffers, result labels or durations enter the predictors. The regression target uses log1p with predictions converted back to milliseconds. Q-error uses a 0.1 ms floor.

| Predictor | Mean absolute error | Median Q-error |
|---|---:|---:|
| Template median | 0.24838 ms | 1.34699× |
| Linear planner-cost fit | 0.12189 ms | 1.20034× |
| XGBoost | 0.03482 ms | 1.03666× |

Short local timings, one machine and a small parameter grid limit generalization. The result measures prediction error. Actual paired timings still drive QueryMind recommendations.

### QueryMind on Olist and Stanford RelBench F1

The isolated PostgreSQL worker ran 156 jobs per source, each with 30 alternating baseline/index read pairs after warm-ups. That gives 9,360 measured pairs across the two sources. Jobs check full results, record the placebo, write overhead and index size, and retain independent JSON plans. The Olist workload filters by amount in BRL centavos. The rel-f1 workload filters by race date. Only the respective training projection enters PostgreSQL.

Each source has 24 fixed ranges and two query templates per range, one grouped and one summary. Both templates, the two physical layouts and all three seeds for a range stay in one split. Eighteen ranges supplied 36 training configurations and six supplied 12 validation configurations. Four additional histogram queries per source stay reserved for blind evaluation. The 216 training and 72 validation rows per fit are repeated measurements of those configurations. Some filter ranges overlap. These results assess new parameters on the same data and machine.

Each source has its own regression model using the plain plan estimates and observation count. The table reports mean absolute error in milliseconds and median Q-error. Lower is better for both.

| Source | Predictor | Mean absolute error | Median Q-error |
|---|---|---:|---:|
| Olist | Template median | 0.67552 ms | 1.33013× |
| Olist | Linear planner-cost fit | 0.20570 ms | 1.19228× |
| Olist | XGBoost | 0.10086 ms | 1.07169× |
| rel-f1 | Template median | 0.21926 ms | 1.80395× |
| rel-f1 | Linear planner-cost fit | 0.02840 ms | 1.07539× |
| rel-f1 | XGBoost | 0.02711 ms | 1.05189× |

The rel-f1 advantage over a cost fit was just 0.00129 ms. Treat this as a local validation result. It does not establish a speedup or performance on different hardware. The audit reconstructs each timing table from lab evidence and recomputes all three errors from saved validation predictions. The two earlier real-source fits and all synthetic results were unchanged after the SALT addition.

### QueryMind on SAP SALT

The private source check covered 411,966 documents and 1,916,685 items in the official training files. Only the 329,557 documents created before the date cutoff entered PostgreSQL. Queries summarize or group item counts by document day. The lab compares the same data with and without a B-tree on the day offset. The task is runtime prediction for these SQL queries. The official test files and later validation documents were excluded.

Across seeds 42, 73 and 101, the 156 jobs produced 4,680 paired read timings. Each job checks full result equality. All repetitions and both layouts of each parameter range remain together. Training used 36 configurations and 216 timing medians. Validation used 12 other configurations and 72 timing medians. Four histogram configurations are reserved for blind evaluation. Some filter ranges overlap, so the comparison measures prediction for unseen query settings on the same local data.

| Predictor | Mean absolute error | Median Q-error |
|---|---:|---:|
| Template median | 2.71587 ms | 3.00810× |
| Linear planner-cost fit | 0.27095 ms | 1.09005× |
| XGBoost | 0.23455 ms | 1.07827× |

**Why QueryMind kept the baseline.** In all 144 training and validation jobs the index reduced median read time. Across jobs the median reduction was 92.77%. The median write penalty was 35.19%, and even the smallest penalty was 26.84%, above the 15% limit. QueryMind kept the original layout in every case. This conclusion applies to the measured warm reads and 128-row insert batches on this machine. The model's prediction error does not decide whether to adopt an index.

Refit `20261223T183403Z-79390c41` reproduced all 19 fits, including validation scores, input digests and training curves. Inspect `runtime-salt-42/` in the published run for the model card, grouped timing rows, predictions and fitted model. The three seeds repeat the same SALT source.

### Artifacts and deployment

The ignored directory `artifacts/s07/runs/<run-id>/` contains metrics-v1.json and one subdirectory per task, source and seed. Published fits have MODEL_CARD.md, parameters, checksums, trained weights and the corresponding diagnostics. Ranking directories retain candidates.json for graph. The runtime directory includes the input table, baseline parameters and validation predictions. Original PostgreSQL samples stay under `artifacts/s07/runtime-grid-v1/` and `artifacts/s07/real-grid-v1/`. Inspect `runtime-olist-42/` and `runtime-rel-f1-42/` inside the run for the real-source cards and saved predictions.

The browser receives only aggregate validation fields from models.local.json. The API reads only a bounded, validated numeric tree representation of the fixed seed-42 receipt ranker. Publication checks this scorer against native XGBoost on the validation pairs. The scorer omits the constant intercept because it cannot affect order. Its margin is uncalibrated. The server never loads Python model pickles. Preserve model files locally and keep the website, API and repository free of raw research rows.

## GraphSAGE

The offline evaluator chooses a ranker separately for each task. Synthetic missing receipts use GraphSAGE. The RelBench F1 constructor task keeps XGBoost. Both decisions come from validation, with the test partitions reserved for held-out evaluation. The online Campus Store report keeps its versioned tree-based advisory scorer and rules fallback. The graph experiment requires historical context and runs outside the API. It cannot change candidate eligibility, exact bounds or review state.

The data preparation guide explains [why the tasks differ](datasets.md). Olist has no compatible capture clock for this experiment. SAP SALT supplies SQL measurements. Neither source enters these graphs. RelBench F1 is a separate masked constructor task and uses its own network and feature definitions.

### Comparison protocol

1. Read the ID from the baseline dashboard export. Require its metrics, source/seed manifests, candidate files and fitted classifiers to match the published evidence. Read each frozen cohort with `verify_frozen(training=True)`. Training readers accept only train and validation. Integrity checks may hash sealed files.
2. For all six fits before optimization, reconstruct observed candidates. Require exactly the same event order, mask keys, candidate order, group sizes and counts as baseline. Recompute all validation metrics from both baseline controls. Build and check each graph. A mismatch stops the run. Use the saved baseline candidate lists for scoring.
3. Build independent time-specific graphs and combine them in disjoint mini-batches. Opaque keys serve joins only. Raw IDs, row positions, cities, reference strings, true links, later corrections and future events are absent from the learned inputs. Node inputs use scaled log amount, log age in minutes, time of day and log visible degree. Each type has its own projection. Both edge directions participate in the two shared mean GraphSAGE layers of width 64.
4. For a receipt, connect its payment only to the merchant. Include every candidate order, up to 24 recent merchant orders and 24 recent payment observations, retaining ties. Include customers for orders and the associated orders of visible payments. Suppress duplicate references and skip hidden payments in history. A payment cannot connect to a later order. The target and its reverse are absent. The score uses the payment embedding, order embedding, elementwise product and the six observable baseline pair features with fixed unit scaling.
5. For F1, a masked entry connects only to its driver. Take up to eight earlier visible driver entries and three per candidate constructor, retaining ties and the associated race nodes. Exclude all events of the prediction day. Use the historical baseline constructor pool and six log-scaled history features. A driver's previous constructor can legitimately appear in the history.
6. Overfit four distinguishable training examples as a diagnostic with dropout disabled. Discard the diagnostic weights and reset the seed. Train with Adam at 0.001, dropout 0.2, groups of up to 32 queries, 20 epochs maximum and patience four. Grouped softmax compares the true candidate with all eligible alternatives for that query. A training query without the answer has no positive and contributes no loss. All validation queries count. Missing answers get zero credit and equal scores share expected rank credit.
7. Retain the earliest epoch with maximum validation mean reciprocal rank (MRR). Average each method's MRR equally over the three seeds, separately by task. Highest mean wins. Exact ties prefer the simple control, then XGBoost, then GraphSAGE. Freeze the decisions in `selection.json` before blind evaluation. The offline `score_default` function applies the recorded choice using only observed graphs and candidates. Native XGBoost scoring runs in a separate process to avoid a crash observed during mixed inference on this Mac.

### Validation results

The published run is `20261224T043555Z-1e2d4950` paired with baseline `20261223T183351Z-b129eb3d`. Independent replay `20261224T043719Z-9398d03a` reproduced epoch losses, scores, validation logits and selected epochs. The results below are unweighted means over seeds 42, 73 and 101.

| Task | Ranker | Coverage | Top 1 | Recall@3 | MRR |
|---|---|---:|---:|---:|---:|
| Synthetic receipts | Nearest time | 100% | 46.90% | 98.99% | 0.7263 |
| Synthetic receipts | XGBoost | 100% | 50.34% | 99.80% | 0.7479 |
| Synthetic receipts | **GraphSAGE** | 100% | 51.54% | 100% | **0.7548** |
| F1 constructor | Most recent team | 98.33% | 91.08% | 92.26% | 0.9247 |
| F1 constructor | **XGBoost** | 98.33% | 91.21% | 92.87% | **0.9268** |
| F1 constructor | GraphSAGE | 98.33% | 87.94% | 92.05% | 0.9092 |

The receipt gain was 0.0068 MRR. GraphSAGE lost to XGBoost on seed 101 and predicted the first choice correctly only about half the time overall. Most receipt groups have two candidates, which makes recall@3 easy. Human verification remains important.

On F1, XGBoost tied the graph on seed 42 and ranked more accurately on both other seeds. The recent-team rule alone got all 82 seed-42 entries right across just four race days. Each other seed missed two true teams during candidate generation. All methods share these misses. Recent history already carries a strong signal. This comparison cannot establish a benefit from graph message passing on F1 or generalization to independent races.

| Task | Seed | Supervised / train | Validation | Best / epochs | Graph MRR | Fit seconds | Peak MiB | Warm ms per query |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Receipts | 42 | 257 / 257 | 82 | 1 / 5 | 0.7571 | 0.249 | 438.7 | 0.0317 |
| Receipts | 73 | 255 / 255 | 83 | 5 / 9 | 0.7664 | 0.426 | 409.0 | 0.0325 |
| Receipts | 101 | 257 / 257 | 81 | 1 / 5 | 0.7407 | 0.245 | 439.6 | 0.0315 |
| F1 | 42 | 831 / 845 | 82 | 1 / 5 | 1.0000 | 1.567 | 572.8 | 0.0491 |
| F1 | 73 | 927 / 957 | 78 | 10 / 14 | 0.8654 | 5.373 | 584.2 | 0.0419 |
| F1 | 101 | 916 / 933 | 82 | 1 / 5 | 0.8623 | 1.645 | 531.1 | 0.0426 |

Fit time covers optimization, validation and checkpoint writes. Each fit runs in a fresh process. Peak memory includes imports, the training diagnostic and graph preparation. Warm inference uses the median of seven passes through packed validation batches divided by the number of queries. Graph construction and model loading are excluded. Replay compares predictions and scores, allowing timing and memory to vary.

### Evidence and demonstration

- The baseline input is `artifacts/s07/runs/<s07-id>/ranking-<source>-<seed>/candidates.json`. The graph root is `artifacts/s08/runs/<graph-id>/`. Preserve `preflight.json`, `selection.json` and `metrics-v1.json` there.
- Each `<source>-<seed>/` folder contains `weights.pt`, `epochs.json`, `validation-logits.json`, `inference-ms.json`, `result.json` with candidate-size breakdowns, and `MODEL_CARD.md`. Research receives a separate aggregate export in ignored `apps/web/src/graph.local.json`. No weights or individual predictions enter the web bundle.
- Open Research, select seed 73 and scroll to GraphSAGE comparison. The bars show the three-seed decision. Expand Validation metrics for the chosen seed, then GraphSAGE epoch history. The dot and checked table row mark the chosen epoch. Switch to seed 101 to see where GraphSAGE lost on receipts. Return to the report to see that evidence and approval still use the existing rule constraints.

The [held-out evaluation](evaluation.md) reports the held-out results for this frozen selection. Keep these metrics out of training and selection.
