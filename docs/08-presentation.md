# 08 · Interview, demo and references

## Explain it in 30 seconds
“An SQL report can run in milliseconds and still miss sales when payment links are broken. My project shows what the observed query counted, tests possible repairs and chooses the one receipt that could narrow the result most. A reviewer can save a correction on a new version. I benchmark an index separately and reject it if any result changes.”

Use that statement once implemented. While building, describe it as a planned capability.

## Three-minute demonstration
- **0:00–0:30.** Run the city report on the synthetic source. Open the join coverage warning. Ask why the Pune amount is only INR 10,000.
- **0:30–1:10.** Show P5 and its duplicate evidence. Present the INR 11,000–11,600 range. Let the visitor choose a single receipt, P2 or P3. Show the two possible outcomes. Point out why the larger payment has zero effect on this city.
- **1:10–1:45.** Open a fresh preview, show two counterexamples, confirm P3 → O4 and point to the remaining order ambiguity for P2. Explain why the conditional answer and the observed answer differ.
- **1:45–2:15.** Approve an evidenced correction on a fresh version. Restore the earlier state, retaining audit history. No raw rows are rewritten.
- **2:15–2:45.** Open a precomputed, clearly dated lab benchmark with measured p50/p95, storage, write overhead and identical results. Mention a case where an index did not help.
- **2:45–3:00.** Show a held-out comparison and one failure. Offer a blind rerun on an unseen seed.

## Five questions to prepare
1. **Why is a foreign key insufficient?** A nullable link can be absent. An existing key can still point to the wrong real order.
2. **Can the model prove a repair?** No. It ranks candidates. Complete enumeration establishes only the range implied by a stated set of assumptions. Verification requires evidence.
3. **Why use deep learning?** It can learn patterns across linked tables. The project measures whether those features improve over simple time and amount matching. Keep a simpler model if validation supports it.
4. **How do you prevent race conditions?** Lock the dataset head, validate expected version, handle repeat requests and commit decision, overrides, head and audit atomically.
5. **How do you know tuning worked?** Require identical rows and repeat the same workload on isolated copies. Weigh latency, storage and writes.

## Portfolio package
One screenshot of two witnesses, one short demo video, the ER diagram, reproducible commands, an experiment log, a limitations section and the code. A CV bullet to fill after testing is “Built a PostgreSQL report verification tool that reduced [specified interval metric] by [measured value] over [N] synthetic cases at one check per case, compared with [baseline].” Use only verified numbers, state synthetic inputs and omit any unmeasured claim.

## Extra features in priority order
1. **Blind interview mode.** Create new small ambiguous cases, hide the known receipt and score the visitor's choice. Included in S09.
2. **Two-world explanation.** Present valid mappings that disagree and highlight exactly which payment changed the answer. Included in S04.
3. **Report evidence export.** Reconstruct a result from its input version, algorithm revision, script configuration, seed and selected evidence. Included in S09.
4. **Changing workload experiment.** Shift merchant popularity and date filters. Ask whether last week's index is still beneficial. Compare with a no-change baseline.
5. **Cost-aware questions.** Suppose reading a scanned bill takes longer than checking a log. Rank candidate questions by predicted reduction per minute, then compare to the equal-cost policy.
6. **Graph of downstream reports.** Track which saved reports depend on a changed row and rerun only those with affected dependencies. Check against a full rerun.

## Reading list
- [OpenAI · AGENTS.md](https://developers.openai.com/codex/guides/agents-md/) for project instructions.
- [PostgreSQL · EXPLAIN](https://www.postgresql.org/docs/current/sql-explain.html) for estimates and the side effects of ANALYZE.
- [PostgreSQL · transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html) for concurrency design.
- [Drien et al. · Query-Guided Resolution in Uncertain Databases](https://u.cs.biu.ac.il/~amstery/files/drien2023query.pdf) for prior work on reducing human checks.
- [Zetzsche et al. · Case ID Revealed HERE](https://link.springer.com/article/10.1007/s12599-025-00935-5) for process-event ID recovery.
- [Stanford RelBench](https://star-project.stanford.edu/relbench/) for temporal splits and learning across relations.
- [PyTorch Geometric · SAGEConv](https://pytorch-geometric.readthedocs.io/en/latest/generated/torch_geometric.nn.conv.SAGEConv.html) and [scikit-learn · Isolation Forest](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html) for model references.
- [Microsoft Research · Query Performance Regression](https://www.microsoft.com/en-us/research/publication/understanding-and-detecting-query-performance-regression-in-practical-index-tuning/) for adverse effects of index selection.

The integration and the paired experiment are proposed student contributions. Prior work exists on all three component problems. The teaching data and thresholds are constructed here, independent of these papers.

## S06.5 · [Dataset integration](10-datasets.md)

Show the Research screen and identify the sample unit, license, source revision and exclusions. Explain why injected errors on real records do not measure naturally occurring fraud. Compare matched real and synthetic results only after evaluation and show failed trials.
