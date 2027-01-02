# Held-out evaluation

## Reading the answer

A city interval describes every feasible payment assignment under the stated matching rules. Width is the high total minus the low total. A narrower interval rules out some totals. It can still exclude the real answer when the rules, observations or receipt are wrong. **Containment** means the hidden city total lies between the endpoints, inclusive. **Exact correctness** requires both endpoints to equal it. Distinct links can give the same exact city total. These bounds carry no statistical confidence level and authorize no repair.

For example, the Pune teaching report permits ₹11,000 to ₹11,600. If the real total is ₹11,000, an interval of ₹11,200 to ₹11,600 would be narrower and wrong. A point of ₹11,600 would also be wrong. The evaluator gives both zero reduction credit and counts the case as unresolved. The fixture and the separate two-world illustration never contribute to the results.

## Reproduce or audit

Use the [research setup](reproduction.md#research-datasets), [classical models](validation.md#classical-baselines) and [GraphSAGE](validation.md#graphsage) first. Keep the same research environment, checkpoints, graphs, verified inputs and PostgreSQL logs. Gated SALT is optional. Only use authorized training files. The demo and portable checks work without any research data.

```sh
make graph-audit
make evaluate
make evidence
make test
make demo
make browser
```

- `make evaluate` imports the scorer before starting any work, runs the graph audit again, verifies the published graph decision against the validation report, saves its digest and checks cohort-v2 manifests. It prepares predictions on observed projections before the scoring stage joins test labels. Classical inference and PyTorch run in separate processes. No fit, tuning, candidate pruning or model reselection occurs.
- The lock and selection pointer under `artifacts/s09/` protect the first evaluation. A repeat uses the saved private ledger. Never tune against these scores or treat another run on those partitions as a new blind result. A genuinely new selection needs an independent test cohort. A changed file or selection fails verification.
- If an older evaluation stopped with a missing `experiments.results` module, restore the matching source files first. Keep the run pointer, manifest, selection and sealed files intact. When `opened.json` exists but `complete.json` is missing, rerun `make evaluate` with the same selection. It checks the saved files and resumes scoring without reading the source test answers again. Stop on a checksum or selection mismatch. For a completed run use `make evidence`.
- `make evidence` replays policies, verifies the recorded timings against the corresponding reserved PostgreSQL logs, recomputes metrics, exports and runs `make research-audit`. The audit compares the dashboard input and all three served files byte for byte. Only the verified aggregate CSV can pass the browser file filter. `make browser` needs Chrome and the local API. It validates the controls at three widths and writes an A4 PDF.
- The standalone bundle is under `artifacts/s09/runs/<id>/report/`. Keep `index.html`, `evidence.json` and `measurements.csv` together. Browser print works offline. The private run folder contains the selection, input checksums, observed examples, prediction files, sealed evaluator ledger, case traces, exclusions and completion checksums. Never share this folder, any source files, model weights or test labels. Each case trace records seed, width endpoints in paise, chosen questions, checks, containment, abstention and elapsed time. The public illustration uses fresh aliases for observed links.

## Experiment record

Run `20261224T050339Z-8d473cd3` used baseline run `20261223T183351Z-b129eb3d` and graph run `20261224T043555Z-1e2d4950`. The selection SHA-256 is `bca404b0b8e73bfce9bbcb6ee5711bc5a0f1f84e040a166e78d72ae7fa974015`. The manifest records the base Git revision, source file hashes, source revisions and local machine. Commit `a263655` contains the scoring code used on this arm64 Mac with Python 3.13.9. All figures below come from that run.

### One Receipt Challenge

Twelve blocks of ten controls use seeds 910000 + 100 × block + index. Twelve new blocks start at 930000 with the same formula. Every block includes an irrelevant large receipt, two pairs, a collision, a retry, a city with no effect, an impossible link and four ordinary cases. The fresh generator varies order times within the legal window. Frozen controls often have tied times. Cases use opaque shuffled identifiers. A unique customer per order supplies graph structure because these cases lack customer histories.

Of 240 cases, 24 had no candidate and 99 already had zero width. All 99 contained the true total. The other 117 include 55 frozen and 62 fresh cases. For each positive starting width, credit equals (initial width − final width) / initial width if the interval contains the independently computed hidden city total, otherwise zero. Each case has equal weight. Repeat random selection ten times with the same stream prefix across budgets. Stop at zero width. Report mean checks to zero only among correct resolved trials. Runtime adds reconstruction, any model scoring and policy execution, excluding file I/O and user wait time.

| Policy | 0 checks | 1 check | 3 checks | Unresolved at 3 |
|---|---:|---:|---:|---:|
| Random | 0% | 51.46% | 99.74% | 0.26% |
| Largest first | 0% | 45.21% | 100% | 0% |
| Smallest score gap | 0% | 56.69% | 100% | 0% |
| Guaranteed reduction | 0% | 70.85% | 79.49% | 20.51% |

Every scored interval contained the true city total. At one check, guaranteed reduction gained 19.39 percentage points over random on matched cases, with paired standard error 3.29 points. Its mean was 68.87% on frozen and 72.60% on fresh cases. The report includes the sample standard deviation of block means. These are descriptive results from a deliberately mixed synthetic suite.

The guaranteed policy abstained on 24 collisions. Two payments competed for three orders. One outcome of any first check could leave the entire width intact. A second check could help, so with three checks the greedy guarantee lost to simpler policies. The ablation removed all model scores and reproduced every guaranteed choice and endpoint. The margin policy uses the smallest raw gap between the top two currently feasible options from the selected synthetic checkpoint at seed 42. A tied gap uses the opaque payment key. No calibrated probability is claimed.

### Two-check follow-up

The abstentions above led to a new policy, so the S09 cases cannot judge it. `python3 -m experiments.next_check` compares policies on 1,200 new synthetic cases with seeds from 950000 and 960000. The suites and measures were fixed before the first run, and the policy was not changed afterwards. This is a follow-up on generated data, not a second blind evaluation. The S09 table and its one-check policy are unchanged.

The policy keeps the one-check guarantee when it is positive. Otherwise it uses the reduction guaranteed after a best second check, then the largest mean reduction across feasible answers. Each suite has 600 cases. The mixed suite repeats the S09 case types and has 290 eligible cases. The crowded suite has two to four payments competing for up to two extra orders and has 420. The table shows the mean share of interval width removed.

| Policy | Mixed, 1 check | Mixed, 2 | Mixed, 3 | Crowded, 1 check | Crowded, 2 | Crowded, 3 |
|---|---:|---:|---:|---:|---:|---:|
| Random | 49.01% | 94.58% | 98.83% | 14.65% | 33.18% | 51.02% |
| Largest first | 42.72% | 94.92% | 98.89% | 16.30% | 42.81% | 61.53% |
| One-check guarantee | 69.26% | 79.27% | 79.31% | 12.91% | 15.98% | 16.06% |
| **Two-check look-ahead** | **76.85%** | **99.96%** | **100.00%** | **31.08%** | **64.68%** | **81.88%** |

Every interval contained the true total. The smallest paired gain was 1.11 points over largest first at three checks on mixed cases, with standard error 0.54. Crowded cases remain hard, and 34.05% were unresolved after three checks. The generator follows the same matching rules as the solver, so these results say nothing about receipts that break them.

### Model cards and limitations

The JSON retains training and validation data summaries, per-seed test counts, timings, confusion counts, candidate-size breakdowns and model metrics. Compare means and sample standard deviations over seeds 42, 73 and 101. Real records can recur across seeds. See [baseline cards](validation.md#classical-baselines) and [graph cards](validation.md#graphsage) for training details.

| Task | Held-out result | Interpretation |
|---|---|---|
| Synthetic receipt ranking | 256 masks. GraphSAGE MRR 0.7370, nearest time 0.7347, XGBoost 0.7277 | The selected graph narrowly led on MRR but its top-1 was 48.25% versus 48.44% for nearest time. The graph MRR was 0.7435 at 1% masking and 0.7724 at 15%. |
| RelBench F1 | 834 masks. Recent team MRR 0.9850, XGBoost 0.9843, graph 0.9816 | XGBoost remains the validation choice. Coverage was 99.76%. Missing candidates score zero, ties share rank credit. This is historical constructor prediction. |
| Mixed synthetic anomalies | 5,197 observations. Forest recall 57.89%, rules 51.97% | The 5% review budget can miss plausible swaps. Inspect ordinary high-value false positives separately. |
| Shared amount stress | Synthetic forest recall 100%, upper whisker 29.06%. Olist forest 67.31%, upper whisker 54.96% | Separate models and native units, same 1% tenfold corruption and 5% review budget. Fractional ties at the cutoff. These are simulated errors on clean copies. |

Olist has no compatible receipt truth for this task. SALT contributes sales-document workloads only. No official SAP test data, duplicate rel-salt family or merchant-disjoint generalization claim is included. Existing training already included the merchants reserved by the optional alternative split.

### QueryMind

Each group stays in one split across all seeds and index layouts. The evidence audit requires both layouts of every reserved group at each seed for every completed runtime source. It checks the original SQL equality flag, recomputes each timing summary and decision, and compares the exported gain, write overhead and index size with the worker record. Sixty reserved pairs supplied 120 actual PostgreSQL 17.6 client medians. The indexed read was faster in 50 pairs and slower in 10. These are local read timings. An index recommendation also requires identical complete results and acceptable write and storage costs.

| Mean absolute error in ms | Template median | Planner cost | XGBoost |
|---|---:|---:|---:|
| Synthetic | 0.4834 | 0.1505 | 0.0730 |
| Olist | 11.0998 | 7.5054 | 8.1604 |
| RelBench F1 | 0.2413 | 0.1749 | 0.3087 |
| SAP SALT | 3.8446 | 2.5640 | 3.6599 |

Inputs use pre-execution estimates and table size only. For unseen templates, the template predictor falls back to the global training median. This affects 36 of 48 synthetic rows and all 24 rows per real source. Each seed's Q-error uses the median ratio with a 0.1 ms floor. No hardware-independent latency claim follows from these trials.
