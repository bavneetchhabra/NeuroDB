# 06 · Delivery plan

One student, roughly 160–190 hours, with an optional second contributor on the UI and evaluation. Each milestone has a testable finish. Build the entire simple workflow before training a model. Use the matching prompt in CODEX_PROMPTS.md and record evidence in STATUS.md.

| ID | Week | Deliverables | Gate |
|---|---|---|---|
| S01 | 1–2 | Local stack, Alembic, seed, dataset listing, health and CI | From an empty test DB, migrate, seed twice idempotently and count 6 orders and 5 captures. Raw writes denied to the app. |
| S02 | 3 | Three read templates, query service, liquid-glass landing and React workspace per docs/09-ui.md | Q1 Pune 10,000, Q2 Bengaluru 800, unmatched 1,600. Dates and filters tested. |
| S03 | 4–5 | DataDNA, candidate builder and exact solver | Flag P2, P3, P5. Four worlds, total 12,000 in each. Unsupported cases have no false range. |
| S04 | 6–7 | Scoring, two witnesses, challenge and interactive evidence | P3 wins by INR 600, P2 by zero. Both possible P3 answers tested. Selecting P2 leaves range unchanged. |
| S05 | 8 | Reviewer role, versioned corrections and restore | v0 unchanged, concurrent edits conflict, replay safe and restore creates a new head. |
| S06 | 9–10 | Generated benchmark data, isolated worker, index comparison | Two plans, measured timings, correct equality check, slowdown and cancellation paths. No source index change. |
| S06.5 | After S06, before S07 | Real and synthetic data integration per [source protocol](10-datasets.md) | License, schema, EDA, separate corruption copies, verified splits, PostgreSQL staging, Research counts and T31–T35 |
| S07 | 11–12 | Classical models on eligible real and synthetic tasks, measured runtime prediction | Publish training history, source sizes and validation metrics. Correct fallback when artifact missing. |
| S08 | 13–14 | GraphSAGE link scorer, comparison, leakage tests | Hidden links and reverse links absent. Ranker compared on identical candidate lists. |
| S09 | 15 | Blind experiments, matched real and synthetic evaluation, export | Per-source metrics, budget comparison, model cards, versioned HTML, JSON and raw CSV all derived from logs. |
| S10 | 16 | Accessibility, packaging, clean install, presentation | Independent setup succeeds and 3-minute offline demo rehearsed. |

## Weekly checkpoints
1. Explain in your own words why a join omits P2. Sketch the relationship diagram. Start PostgreSQL locally.
2. Convert the contract into migrations. Seed snapshot zero. Write a DB test that confirms the stored amount is paise.
3. Show the observed results and a separate coverage warning on screen. Use a read-only template preview.
4. Implement exact retry checks and eligibility rules. Test different merchant, boundary minutes and wrong ID.
5. Enumerate only complete mappings. Add collision handling, component limits and two-city bounds.
6. Implement width reduction, both witnesses and explanatory text. Record a first short demo.
7. Add challenge controls, replay and randomized small examples. Ask a classmate to pick one receipt.
8. Add the decision transaction, stale-head guard, audit view and restore. Freeze the first integrated demo.
9. Generate a larger synthetic lab. Capture plan JSON and measurements without an index.
10. Compare a fixed index, collect overheads and validate exact equality. Finish the three-module demo.
    - **S06.5 gate** Integrate Olist, authorized SAP SALT and suitable Stanford RelBench tasks. Validate the synthetic controls and compatibility matrix before fitting.
11. Generate labeled training copies and split chronologically. Establish deterministic baselines and fit anomaly ranking.
12. Fit XGBoost for link ranking and query latency. Record failures and test fallback.
13. Build the relational graph. Audit each message path for leakage. Overfit a tiny training-only batch as a pipeline check.
14. Evaluate the graph, time inference and compare rankings. Choose the default from validation.
15. Run held-out cases once under the frozen protocol. Publish artifacts, limitations and experimental tables.
16. Rebuild in a clean environment, practice the demo, capture screenshots and prepare the interview story.

## What to cut first
Drop optional services, public hosting, arbitrary SQL, chat, automatic schema onboarding, multi-user cloud auth, custom animations and extra deep models. If compute is tight, keep the GraphSAGE comparison offline on a smaller subset and report the size. Avoid sacrificing the independent fixture, reviewer transaction, measurement controls or leakage checks.

## Work split for a team
The owner of database services maintains schemas, versions and worker isolation. The owner of ML implements generation, splits, ranking and evaluation. The interface owner builds the challenge, mock-free dashboard, accessible views and demo. Agree on OpenAPI changes together. For a solo build, the same boundaries become sequential weekly tasks.
