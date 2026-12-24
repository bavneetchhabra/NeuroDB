# NeuroDB · Quick start

Install Python 3.12+, Make, Node.js 24, npm and Docker with Compose. Start Docker, then run the following commands in the project folder.

```sh
make setup
make test
make demo
```

Open [NeuroDB](http://127.0.0.1:8000/), select Campus Store and Pune, then analyze the city total. In Challenge, try P2 and replay with P3. Use `make down` to stop local services without removing database volumes. For the independent no-Docker example run `python3 starter/demo.py`.

See the [release guide](docs/14-release.md) for the full demonstration and the [README](README.md) for optional research. The following build plan is retained as historical context.

**Goal** — Build one local web app that answers three questions about a SQL report. What did the query count? Which missing evidence could change the answer? Can an index make this report faster without changing the result?

## Paste this into Codex

> Build NeuroDB as my major Computer Science project. Read AGENTS.md, STATUS.md, QUICKSTART.md, CODEX_PROMPTS.md and docs/09-ui.md first. Preserve working code and use the existing data, API and test contracts. Keep everything local and free.
> 
> Use https://liquid-liquid-glass-landing-page-with-real-refract-v1.21st.app as the visual target. Match its layout, Schibsted Grotesk typography, pastel aurora, floating glass navigation, six-theme selector, motion and draggable refractive lens as closely as possible. The lens should visibly bend the content beneath it. Apply that same design language across every screen with original NeuroDB copy and working controls.
> 
> Avoid a generic AI-generated website. No stock admin layout, repetitive card grids, fake metrics, filler sections or decorative buttons. Make the One Receipt Challenge the centerpiece of the demo. Keep SQL, charts, tables and amounts crisp. Compare rendered screenshots with the reference at desktop and mobile sizes, test interactions and fix visible mismatches.
> 
> Start with S01 only. Record the design requirements now and implement the interface from S02 onward. Run the tests, update STATUS.md and explain the result in simple language. If the reference is unavailable, use the detailed visual brief and identify anything you could not verify.

## Essential context for every session

- **Deliverable** — A CS major project with an interactive demonstration, reproducible software tests, a measured ML versus deep learning comparison and a research report. Target one student over 16 weeks. Start with a deterministic version.
- **DataDNA** finds missing links, duplicate captures and suspicious records. **ProofDB** builds possible mappings and chooses the most useful receipt. **QueryMind** compares a report's execution plans and runtime on an isolated copy. One report run records the version, query, assumptions and evidence.
- **Signature feature** — Give an interviewer exactly one receipt to inspect. Show two valid database states that disagree, then measure how much their answer shrinks the selected total's range. Explain why a smaller transaction can matter more. Add a blind randomized replay.
- **Stack** — Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 17, React with TypeScript, Docker Compose. Later add scikit-learn, XGBoost and GraphSAGE in PyTorch Geometric. Standard-library SQLite is for the portable example only. No separate graph database, cloud account or LLM is needed.
- **Integrity** — Source stays unchanged. Keep observed, hypothetical and approved totals separate. A model ranks suggestions. Only reviewed evidence creates a new version. Tune only a disposable copy and reject any change in returned rows.
- **Order of work** — S01 seed and tests, S02 UI and reports, S03 detection and alternatives, S04 challenge, S05 review and history, S06 SQL experiments, [S06.5 real and synthetic dataset integration](docs/10-datasets.md), S07 classical ML, S08 graph model, S09 evaluation and evidence, S10 release. Finish one gate at a time.

## Exact reference case

All records belong to merchant M1 on 12 November 2026 UTC. Times are minutes after midnight. Integer amounts here are paise. Each capture can pay one eligible order of the same price and merchant 0 to 30 minutes after order creation. Each order can be paid once or stay unpaid. Repeated provider references with identical fields are retry copies in this example.

| Order | City | Paise | Minute |
|---|---|---:|---:|
| O1 | Pune | 1000000 | 480 |
| O2 | Pune | 100000 | 500 |
| O3 | Pune | 100000 | 501 |
| O4 | Pune | 60000 | 520 |
| O5 | Bengaluru | 60000 | 521 |
| O6 | Bengaluru | 40000 | 540 |

| Capture | Reference | Observed order | Paise | Minute |
|---|---|---|---:|---:|
| P1 | A1 | O1 | 1000000 | 482 |
| P2 | A2 | null | 100000 | 502 |
| P3 | A3 | null | 60000 | 522 |
| P4 | A4 | O6 | 40000 | 542 |
| P5 | A4 | O6 | 40000 | 542 |

**Acceptance in rupees.** Raw Pune join 10,000. P5 repeats P4. Four possible complete mappings give Pune 11,000 or 11,600. P2 has two Pune candidates and no influence on the width of the range. P3 crosses cities and can eliminate 600 of uncertainty. After confirming P3 to O4, two possibilities remain but both give 11,600. A single approved P3 correction alone gives a stored join of 10,600 because P2 is still absent. Keep that distinction visible.

## Read only what the current milestone requires

| Task | Sections in this document |
|---|---|
| First session | This overview, 02 data design, 06 S01, SQL appendix |
| Reports and review | 01 product, 02 system, 03 algorithms, 04 API |
| Machine learning | 03 algorithms and 05 research |
| Tests and handoff | 06 milestones, 07 quality, 08 interview and prompt appendix |

The numbered chapters below are the full design. The SQL appendix defines the starting schema and report templates. When using the ZIP, the editable files in docs/ and contracts/ are the source for future changes. The standalone report can also be used without the ZIP.
