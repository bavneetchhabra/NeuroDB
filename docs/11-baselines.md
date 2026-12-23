# S07 · Classical baselines

This is the validation report for local run `20261223T180703Z-b62e9279`. All three cohort seeds were frozen before fitting. The held-out evaluation belongs to S09. Sample sizes, timings and scores describe the recorded run. Training on another machine can change the measurements.

## Reproduction

1. Follow the [source guide](10-datasets.md) using Python 3.12 or 3.13. Start Docker, run `make setup`, `make demo` and `make test`, then create the research environment from [the pinned dependencies](../experiments/requirements.txt). On macOS, XGBoost needs an OpenMP runtime. This run used Python 3.13.9 with the local Anaconda libomp, scikit-learn 1.7.2 and XGBoost 3.1.3.
2. Run `make research` once to prepare the permitted inputs and six source-specific SQL trials. Run `make research-audit` to verify existing evidence. The regular application starts without research data or training dependencies.
3. Run `make runtime-grid` with the lab idle. It uses the isolated worker, reuses verified measurements, logs failed attempts separately and resumes missing configurations on a retry. Timings are machine-specific. Keep each environment in its own checkout or evidence directory.
4. Run `make train` for leakage checks, fitting, publication, a new web build and an audit. If the timing grid is incomplete the runtime comparison stays pending. Corrupt evidence fails verification. Use `make train-replay` to refit from frozen rows and the very same observations. It compares every score, loss history, split count and input manifest. Wall time and serialized file bytes are excluded from this equality check.
5. Open Research. Change the experiment seed to inspect source counts and the corresponding fits. Expand **All validation metrics** and **Training curve**. The runtime experiment pools the three workload seeds with a fixed model seed of 42. Tree count and elapsed fit time are reported for Isolation Forest. Boosted models additionally show their training objective by round.
6. Run `make browser` with Chrome. Open a report and inspect the eligible orders. A pinned XGBoost margin can order the choices for inspection. Equal scores receive equal rank. Every branch, feasible assignment and rule remains available. A missing or invalid local scorer falls back to the visible **Rules only** badge.

To use an existing environment, set RESEARCH_PYTHON to its Python executable. The direct module commands below also work in an activated Windows research environment.

| Make target | Direct commands from the repository root |
|---|---|
| runtime-grid | `python -m experiments.runtime` |
| train | `python -m experiments.leakage`, `python -m experiments.train`, then the train-audit commands |
| train-audit | `python -m experiments.publish`, `python -m experiments.dashboard --all-seeds`, `npm --prefix apps/web run build`, `python -m experiments.evidence` |
| train-replay | `python -m experiments.replay` |

## Data boundaries

- Only allowlisted observed projections from cohort-v2 supply model features. Check file hashes against frozen manifests, verify source revisions and split chronology, and hash sealed bytes without decoding test targets during fitting. Event keys join observations to offline supervision. Every encoder, standardizer, threshold reference and model is fitted from training observations only. The 5% review budget sets the validation operating point.
- The separate evaluator uses validation labels for metrics. A training loss can use masked training targets after the candidate pool is built. Unknown targets never enter via reverse edges, related copies or later events. The leakage audit remaps identifiers and shuffles real input rows before comparing every candidate vector and score used by the simple controls.
- Olist supports a common amount experiment only. Preserve integer BRL centavos, omit purchase dates and order keys from the model, and keep the synthetic INR model separate. Real datasets repeat under new seeded corruptions. These are repeated experiments on the same underlying records.
- For rel-f1, predict constructor links from earlier visible races. Every race on a given day is scored before updating history. The candidate pool consists of constructors visible in the last 365 days. Driver and constructor keys define joins only. No names, race outcomes or answer columns enter the feature matrix. This is a custom masking experiment.
- For synthetic receipts, use research-v1. Generate the candidate list at payment time from matching observed merchant, price and a lag of zero through 30 minutes. Exclude orders reserved by already visible captures. Never add a missing true answer. The production solver still applies its complete pinned snapshot and collision constraints. Ranking runs after reconstruction and cannot alter a bound.
- SALT is gated and rel-salt belongs to the same family. Each real SQL workload supplies one distinct configuration. Both real-source runtime fits remain pending until additional independently measured query configurations exist.

## Validation results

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

## QueryMind

The lab recorded 168 paired trials from 56 distinct configurations across three research-v1 snapshots. Each job used 30 alternating pairs after warm-ups, complete result equality, separate JSON plans, a placebo and write samples. Only observed training rows entered the temporary PostgreSQL copies. The grid fixes October Q1/Q2 windows for training and November Q1/Q2 windows for validation. Both index variants and every seed of a parameter set stay together. All Q3 configurations and wide windows remain reserved.

The model table has 216 training and 72 validation rows from 36 and 12 distinct configurations. A single hardware and PostgreSQL setting combination is required. The feature list contains plain planner cost, estimated rows, width, depth, node, join, scan and sort counts, plus the known table sizes. The prediction target is the median warm client elapsed time. No actual-plan statistics, buffers, result labels or durations enter the predictors. The regression target uses log1p with predictions converted back to milliseconds. Q-error uses a 0.1 ms floor.

| Predictor | Mean absolute error | Median Q-error |
|---|---:|---:|
| Template median | 0.24838 ms | 1.34699× |
| Linear planner-cost fit | 0.12189 ms | 1.20034× |
| XGBoost | 0.03482 ms | 1.03666× |

Short local timings, one machine and a small parameter grid limit generalization. The result measures prediction error. Actual paired timings still drive QueryMind recommendations.

## Artifacts and deployment

The ignored directory `artifacts/s07/runs/<run-id>/` contains metrics-v1.json and one subdirectory per task, source and seed. Published fits have MODEL_CARD.md, parameters, checksums, trained weights and the corresponding diagnostics. Ranking directories retain candidates.json for S08. The runtime directory includes the input table, baseline parameters and validation predictions. Original PostgreSQL samples stay under `artifacts/s07/runtime-grid-v1/`.

The browser receives only aggregate validation fields from models.local.json. The API reads only a bounded, validated numeric tree representation of the fixed seed-42 receipt ranker. Publication checks this scorer against native XGBoost on the validation pairs. The scorer omits the constant intercept because it cannot affect order. Its margin is uncalibrated. The server never loads Python model pickles. Preserve model files locally and keep the website, API and repository free of raw research rows.
