# 01 · Product and user experience

## Purpose
A college store has five captured payment rows. Some records arrived twice. Two have no order ID. A normal SQL join quietly drops them. The analyst wants a trustworthy city total and a reviewer wants to inspect as few receipts as possible. An engineer wants faster reports without changing their meaning.

**Research objective.** With a fixed number of human checks, can a system guided by the selected report reduce uncertainty faster than checking the largest anomaly? Can it then reduce report latency while returning identical rows for the same approved data?

### What ships
| Priority | Feature | Why it matters |
|---|---|---|
| P0 | Read-only report catalog, immutable synthetic snapshots, visible join omissions | Explains the existing SQL answer |
| P0 | DataDNA rules, issue evidence and an exact duplicate preview | Separates a repeated capture from a missing link |
| P0 | ProofDB candidates, global constraints and possible totals | Makes ambiguity visible |
| P0 | One Receipt Challenge, alternative witness pair, priority by report | Demonstrates the unique decision in one minute |
| P0 | Review, append-only version, audit history and revert | Makes a correction reproducible |
| P0 | QueryMind plan comparison, fixed candidate indexes and equality guard | Evaluates performance safely |
| P1 | Isolation Forest, XGBoost link ranker and runtime model, GraphSAGE comparison | Adds trainable ML and deep learning with controlled tests |
| P1 | Frozen blind cases, human-check budgets, exportable evidence and measured model comparisons | Supports a paper and a CV |
| Later | Read replica connector, advanced SQL, live drift alerts, model registry, private local explanation model | Add individually only after measuring a need |

**Minimum complete engineering demo** includes P0. **Full CS major submission** includes P0 and P1. Custom database connections, autonomous repair, arbitrary SQL, hosted deployment and payments are outside the semester build.

## Required visual direction
Follow docs/09-ui.md. The liquid-glass landing page leads directly to the working application.

## Screen flow
1. **Home** — show active dataset and version, ingestion timestamp, row counts, captured amount before joining, issues by type, and a single “Open a report” button. Provide a fixed sample, a new generated case, and prior runs. Label synthetic data.
2. **Report** — choose one of three templates, dates and city or merchant. Show read-only SQL, observed rows, omitted payments and duplicate warnings. A visible Analyze button opens a version-pinned run. Switch tabs for Observed, Conditional, Approved. Show the approved version only if it exists.
3. **Evidence** — list payment, reason, evidence, affected report, amount and expected consequence. Drill in to see the original row, candidates, timing, evidence and disqualifying rules. Show calibrated probabilities only when validated. A model score has its own label.
4. **One Receipt Challenge** — ask the visitor to pick one receipt. Record the choice before revealing the recommendation. Provide two plausible mappings side by side, highlight changed cells and show the remaining INR interval. Start a fresh case to replay. Training labels must remain unavailable here. Demo answers are stored separately from offline evaluation truth.
5. **Review** — show proposed exclusion or link, source and target values, reason, report difference, reviewer identity, and expected parent version. Allow approve, reject and defer. Require evidence for approval. An approval writes a new version. Stale decisions offer reload. Rerun the report after a change.
6. **Query lab** — side-by-side plans, wall time, p50 and p95, number of runs, plan cost units, storage and insert overhead. Mark unchanged or slower outcomes honestly. Only offer an evidence-backed recommendation. A running job displays progress and cancellation.
7. **Timeline** — compare any two versions of the same dataset. Explain who approved each change and when. Restore by appending a copy of an earlier version. Past runs stay attached to their original inputs.
8. **Research and export** — dataset scale, model version, random seeds, splits, confusion matrix, ranking and interval results, failed comparisons. Download a static HTML evidence report and JSON, plus metrics CSV. Use the browser's print option for a PDF.

### Design for an interview
Use a left navigation rail on desktop, a stacked panel layout on phones. Show the observed amount, allowed range and next check in a single row. Separate the active data version from a simulation with a persistent banner. Pair each colour with wording and an icon. Use accessible labels, tab navigation, focus restoration, legible amounts, and a plain table alternative to graphs. Include loading, permission denied, no data, stale version, timeout, no feasible scenario, over-limit and missing-model states.

### How the original three ideas fit
DataDNA finds questionable evidence. ProofDB explains the range of possible answers, including the effect of each receipt. QueryMind benchmarks whichever version the reviewer selects. The public interface linking them is a report run and its evidence. Correcting a payment may legitimately change a total. Tuning an index must preserve it. Show the two changes on separate charts.

### Guard against scope creep
Start with a closed world of single-capture INR orders. Every genuine payment maps to one eligible order, each order has at most one captured payment, and orders may be unpaid. Exclude refunds, cross-currency trades, partial payments, split settlements and many-to-many matches. Mark unsupported data clearly. A plausible reconstruction has no authority over the original record. Label working title and untested claims accordingly.

## S06.5 · [Dataset integration](10-datasets.md)

The Research view tracks dataset provenance, sample sizes and split counts for synthetic and real sources. Add training history and measured model performance as runs finish. Separate native labels from injected errors.
