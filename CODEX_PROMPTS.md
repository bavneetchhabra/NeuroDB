# Copy one prompt at a time

Open the extracted NeuroDB folder as the project root. Start a session with the first prompt. If you resume in a new conversation, ask Codex to read the progress file and pick up the requested milestone. Run the demo for each milestone before continuing. Treat the documentation as the project specification.

## Required UI for every milestone
Use [this liquid glass reference](https://liquid-liquid-glass-landing-page-with-real-refract-v1.21st.app) and docs/09-ui.md. Preserve this requirement between sessions. Use the same visual language on every screen. In UI milestones compare rendered screenshots and test touch and keyboard controls.

## S01 · Database foundation
> Record docs/09-ui.md as the design target for S02 and later. Read AGENTS.md, STATUS.md, docs/01-product.md, docs/02-system.md, docs/06-milestones.md and the SQL/API contracts. Run all portable tests. Build S01 only. Set up a local FastAPI project, locked dependencies, PostgreSQL 17 via Compose, migration and seed roles, and a restricted app role. Translate the reference schema into Alembic. Map the JSON fixture to version 0, implement idempotent seed, health and dataset list. Create documented setup, up, down, migrate, seed and test commands with direct equivalents. Test the migration on an empty test database, seed twice and verify the counts and raw-write restrictions. Add CI for available checks. Update STATUS.md. Explain exactly what runs and what is still pending. Do not deploy or use paid services.

## S02 · First visible product
> Read AGENTS.md and STATUS.md, then S02 and docs/04-interfaces.md. Follow docs/09-ui.md and match the reference hero and translucent workspace. Implement the draggable refractive lens and six functional themes. Verify the three specified viewport sizes. Keep existing work. Implement the three allowlisted report templates with typed, bound parameters and pinned versions. Show joined totals separately from omitted capture count and value. Build a React TypeScript dashboard and read-only SQL preview with fixture selection, empty, error and loading states. Test T03–T05 and the fixture totals. Run backend and UI checks, update README and STATUS, and give me a brief demonstration walkthrough.

## S03 · Detect and reconstruct
> Implement S03 using docs/03-intelligence.md sections A–C and the golden scenario. Add DataDNA rules, reason codes, candidate generation, connected components and bounded collision-free enumeration. Keep the starter independent as an oracle. Add evidence and scenario endpoints through the existing run service and UI. Include all eligible options even when a model later ranks them. Verify T06–T10 and T28–T29, compare the database solution with the starter and finish with a plain-language explanation and STATUS update.

## S04 · One Receipt Challenge
> Implement S04 using section D and docs/09-ui.md. Keep both choices visually neutral until selection. Score questions by guaranteed reduction of the selected city interval. Return low/high witnesses. Build a keyboard-friendly challenge screen with two possible worlds, the visitor's choice, the suggested check, remaining uncertainty and replay. Keep the answer hidden until the user has chosen, and keep demo evidence separate from evaluation labels. Test both O4 and O5, zero impact, no candidate and ties. Run a browser flow, review the result at desktop and phone widths and update STATUS.md.

## S05 · Approve and restore
> Implement S05. Follow the transaction protocol in docs/02-system.md. Add local reviewer and operator credentials, audit history, head locking, request replay protection, reject, defer, approve and version restore. Verify dataset membership and current evidence inside the transaction. Keep original rows and old runs unchanged. Implement timeline and proposal views. Exercise T13–T17 and T30 with real PostgreSQL transactions and record outcomes in STATUS.md.

## S06 · QueryMind laboratory
> Implement S06. Read docs/03-intelligence.md section E. Generate scalable synthetic data, provision an isolated benchmark worker with a separate lab DB, and compare only approved fixed index definitions. Parse JSON plans, verify complete rows including repeats, record paired timings, write overhead, index bytes and timeouts. Display both faster and slower outcomes. Reject main-database targets. Run T18–T21 and a small real timed trial. Save logs, commands and outstanding limitations. Do not invent measurement values.

## S06.5 · Integrate real and synthetic datasets
> After S06, read docs/10-datasets.md and docs/05-research.md. Reuse the pinned downloaders, chronology and PostgreSQL checks. Verify Olist, SAP SALT and each selected Stanford RelBench database independently. Preserve raw data, respect gated access, inspect schema compatibility, profile data and generate errors only in separate observed copies. Freeze grouped splits, audit leakage and validate multi-seed synthetic and real data. Publish only aggregate provenance and sample sizes to Research. Run T31–T35 and record limits in STATUS.md before S07.

## S07 · Train the baselines
> Implement S07 using docs/05-research.md and verified cohort-v2 manifests. Read docs/10-datasets.md, use research-v1 for offline synthetic work and keep repeated timing configurations together. Run make research-audit against the local evidence. Run make runtime-grid and make real-grid in the idle PostgreSQL lab before fitting. Use make salt only after publisher authorization. Fit suitable real and synthetic cohorts separately. Use only measured PostgreSQL runtime labels. Publish actual training history and validation results in Research. Separate observed files from private truth, seed corruption, enforce temporal splits and build leakage checks. Compare rules with Isolation Forest, nearest-time match with XGBoost, and template medians with a pre-execution XGBoost runtime predictor. Make training and evaluation reproducible. Save model cards and a versioned metrics file. If a label source is insufficient, mark that experiment pending. Never block the app on models. Test T22–T24 and document outcomes.

## S08 · Deep learning
> Implement S08 with a small CPU-first PyTorch Geometric training command. Use typed customer, order, merchant and payment nodes with GraphSAGE. Mask every target, reverse edge and future event. Verify this in automated tests. Reuse the exact S07 candidates.json lists in the published artifacts/s07/runs directory and the frozen cohort-v2 splits for compatible sources. Check docs/11-baselines.md and compare the S07 validation masks before training. Keep RelBench tasks separate. Publish measured epoch history. Log coverage, top-1, recall@3, MRR, memory and inference times. Select the default on validation before running held-out evaluation. If the ranker loses, keep the stronger baseline and explain the result. Update STATUS.md with paths and reproducible commands.

## S09 · Blind test and evidence
> Implement S09. Compare compatible real and synthetic tasks with matched budgets and per-source results. Audit dashboard numbers against logs. Generate at least 100 small blind cases with unseen seeds, and run the four receipt selection policies under budgets 0, 1 and 3. Record per-case results and excluded cases. Produce a versioned HTML report, JSON, measurements CSV, two-world evidence and graphs derived from logs. Support print to PDF. Test T25 and T26. Document the precise difference between a narrower interval and a correct answer. Update STATUS.md.

## S10 · Release and viva
> Implement S10. Verify dataset attribution and packaging restrictions, then repeat the visual and interaction checks in docs/09-ui.md across all screens. Review every gate in docs/07-quality.md against actual commands and logs. Rehearse setup in a clean isolated workspace. Test mobile and keyboard flows, fix defects and rerun regression tests. Finish documentation, a three-minute demo, one honest failure example, architecture diagrams and CV bullets supported by the measured results only. Check for credentials, real data, hidden labels and generated artifacts before packaging. Report remaining limitations. Do not push to a public remote or deploy.

## Resume a half-finished milestone
> Read AGENTS.md and STATUS.md. Inspect the current files, existing changes and most recent failing test. Continue the earliest unfinished gate within the current milestone. Preserve working features. Reproduce the issue, add a test and fix the cause. Run relevant checks. Record precisely what you verified and leave missing external dependencies visible.

## Review a completed milestone
> Review this milestone as a senior engineer and a university examiner. Check correctness, unsupported claims, privacy, incomplete edge cases, model leakage, SQL equality and reproducibility. Use evidence from files and tests. Fix issues within scope, rerun checks and summarize any remaining risks. Then ask me five viva questions with short model answers.
