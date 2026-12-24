# S08 · GraphSAGE link ranking

## What changed

The offline evaluator now chooses a ranker separately for each task. Synthetic missing receipts use GraphSAGE. The RelBench F1 constructor task keeps XGBoost. Both decisions come from validation, with the test partitions reserved for S09. The online Campus Store report keeps its versioned S07 advisory scorer and rules fallback. The graph experiment requires historical context and runs outside the API. It cannot change candidate eligibility, exact bounds or review state.

The original S07 comparison is [documented here](11-baselines.md). The data preparation guide explains [why the tasks differ](10-datasets.md). Olist has no compatible capture clock for this experiment. SAP SALT supplies SQL measurements. Neither source enters these graphs. RelBench F1 is a separate masked constructor task and uses its own network and feature definitions.

## Run it

Start with a complete published S07 run and the original frozen data on disk. On a clean checkout, follow [the training guide](reproduction.md#s07-training-and-demonstration) first. Use the same Python research environment for all commands. The application and portable tests run without torch. No database server or GPU is needed for fitting from the prepared files.

```sh
.venv-research/bin/python -m pip install -r experiments/graph-requirements.txt
make graph-check
make graph
make graph-replay
```

Use `make graph-audit` to recheck saved weights, validation predictions, remapped IDs and defaults without training. Run `make research-audit` to rebuild the dashboard and check the web bundle against the logs. For the full UI checks run `make browser` with the application available on port 8000. The measured run used macOS arm64, Python 3.13.9, PyTorch 2.15.0, PyTorch Geometric 2.7.0 and one CPU thread per model. Timings and memory depend on the machine.

For Windows, activate the research environment and use `python -m pip install -r experiments/graph-requirements.txt`. Run the modules below from the repository root in order. The same commands work on macOS and Linux with an activated environment.

| Goal | Direct equivalent |
|---|---|
| Check graphs | `python -m unittest discover -s tests -p test_graph_slices.py -v`, `python -m unittest -v experiments.test_graph_model`, `python -m experiments.graph_inputs` |
| Fit and publish | `python -m experiments.graph_run`, then `python -m experiments.graph_report`, followed by both audits below |
| Audit models | `python -m experiments.graph_report --audit`, then `python -m experiments.graph_inference` |
| Audit UI | `python -m experiments.dashboard --all-seeds`, `npm --prefix apps/web run build`, `python -m experiments.evidence` |
| Replay | `python -m experiments.graph_run --replay` |

A new S07 publication has a new ID. Research marks any previous comparison as pending until the graph experiment is rerun against the current inputs. An interrupted fit leaves the previous publication intact. Keep failed run directories for diagnosis.

## Comparison protocol

1. Read the ID from the S07 dashboard export. Require its metrics, source/seed manifests, candidate files and fitted classifiers to match the published evidence. Read each frozen cohort with `verify_frozen(training=True)`. Training readers accept only train and validation. Integrity checks may hash sealed files.
2. For all six fits before optimization, reconstruct observed candidates. Require exactly the same event order, mask keys, candidate order, group sizes and counts as S07. Recompute all validation metrics from both S07 controls. Build and check each graph. A mismatch stops the run. Use the saved S07 candidate lists for scoring.
3. Build independent time-specific graphs and combine them in disjoint mini-batches. Opaque keys serve joins only. Raw IDs, row positions, cities, reference strings, true links, later corrections and future events are absent from the learned inputs. Node inputs use scaled log amount, log age in minutes, time of day and log visible degree. Each type has its own projection. Both edge directions participate in the two shared mean GraphSAGE layers of width 64.
4. For a receipt, connect its payment only to the merchant. Include every candidate order, up to 24 recent merchant orders and 24 recent payment observations, retaining ties. Include customers for orders and the associated orders of visible payments. Suppress duplicate references and skip hidden payments in history. A payment cannot connect to a later order. The target and its reverse are absent. The score uses the payment embedding, order embedding, elementwise product and the six observable S07 pair features with fixed unit scaling.
5. For F1, a masked entry connects only to its driver. Take up to eight earlier visible driver entries and three per candidate constructor, retaining ties and the associated race nodes. Exclude all events of the prediction day. Use the historical S07 constructor pool and six log-scaled history features. A driver's previous constructor can legitimately appear in the history.
6. Overfit four distinguishable training examples as a diagnostic with dropout disabled. Discard the diagnostic weights and reset the seed. Train with Adam at 0.001, dropout 0.2, groups of up to 32 queries, 20 epochs maximum and patience four. Grouped softmax compares the true candidate with all eligible alternatives for that query. A training query without the answer has no positive and contributes no loss. All validation queries count. Missing answers get zero credit and equal scores share expected rank credit.
7. Retain the earliest epoch with maximum validation mean reciprocal rank (MRR). Average each method's MRR equally over the three seeds, separately by task. Highest mean wins. Exact ties prefer the simple control, then XGBoost, then GraphSAGE. Freeze the decisions in `selection.json` before S09. The offline `score_default` function applies the recorded choice using only observed graphs and candidates. Native XGBoost scoring runs in a separate process to avoid a crash observed during mixed inference on this Mac.

## Validation results

The published run is `20261224T043555Z-1e2d4950` paired with S07 `20261223T183351Z-b129eb3d`. Independent replay `20261224T043719Z-9398d03a` reproduced epoch losses, scores, validation logits and selected epochs. The results below are unweighted means over seeds 42, 73 and 101.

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

## Evidence and demonstration

- The S07 input is `artifacts/s07/runs/<s07-id>/ranking-<source>-<seed>/candidates.json`. The S08 root is `artifacts/s08/runs/<graph-id>/`. Preserve `preflight.json`, `selection.json` and `metrics-v1.json` there.
- Each `<source>-<seed>/` folder contains `weights.pt`, `epochs.json`, `validation-logits.json`, `inference-ms.json`, `result.json` with candidate-size breakdowns, and `MODEL_CARD.md`. Research receives a separate aggregate export in ignored `apps/web/src/graph.local.json`. No weights or individual predictions enter the web bundle.
- Open Research, select seed 73 and scroll to GraphSAGE comparison. The bars show the three-seed decision. Expand Validation metrics for the chosen seed, then GraphSAGE epoch history. The dot and checked table row mark the chosen epoch. Switch to seed 101 to see where GraphSAGE lost on receipts. Return to the report to see that evidence and approval still use the existing rule constraints.

The [S09 evaluation](13-blind-evidence.md) now reports the held-out results for this frozen selection. Keep these metrics out of training and selection.
