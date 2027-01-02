# NeuroDB

[![Build and tests](https://github.com/bavneetchhabra/NeuroDB/actions/workflows/foundation.yml/badge.svg?branch=main)](https://github.com/bavneetchhabra/NeuroDB/actions/workflows/foundation.yml)
[Quick start](docs/guide.md) · [Architecture](docs/architecture.md) · [API](contracts/openapi.json) · [Evaluation](docs/evaluation.md)

**Which missing receipt would change your SQL report?** NeuroDB traces payments omitted by a join, computes the totals consistent with the evidence, and recommends the next receipt to check. A reviewer can approve a correction without changing the original data.

![The One Receipt Challenge shows two valid assignments. Moving P3 between Bengaluru and Pune changes Pune’s total by ₹600.](docs/images/receipt-challenge.jpg)

## Try the case

The synthetic Campus Store report shows **₹10,000** for Pune. Two unlinked payments worth ₹1,600 are missing from the join. Neither has a confirmed city. Four assignments satisfy the matching rules, leaving two possible Pune totals.

| Receipt | Eligible orders | What checking it tells you |
|---|---|---|
| P2 · ₹1,000 | Both in Pune | The city total could still be ₹11,000 or ₹11,600. |
| P3 · ₹600 | One in Pune, one in Bengaluru | The answer settles the city total, even while P2's order remains unknown. |

### Run the example with Python

Use Python 3.12 or newer. The [independent reference implementation](starter/demo.py) runs with the standard library and writes nothing to disk.

```sh
git clone https://github.com/bavneetchhabra/NeuroDB.git
cd NeuroDB
python3 starter/demo.py
python3 starter/demo.py --p3 O4
python3 starter/demo.py --p3 O5
```

### Run the full application

Start Docker with Compose and install Make, Node.js 24 and npm. From the repository root, run

```sh
make setup
make test
make demo
```

Open [the dashboard](http://127.0.0.1:8000/), choose **Try the challenge**, check **P2**, then replay with **P3**. Explore the [API](http://127.0.0.1:8000/docs) or follow the [walkthrough](docs/guide.md#play-the-one-receipt-challenge). Use `make down` to stop the services and retain your data.

The app runs locally with synthetic data and rule-based suggestions. The initial setup downloads dependencies. No model weights, third-party datasets or account credentials are required for the demo.

## Explore the local application

Choose **Open report → 90-second tour** for a guided Campus Store case. Start from the stored join, compare possible links, check a receipt and inspect a real query plan. The tour uses version zero even after later approvals.

- **Analyze payments → Explore relationships** opens a draggable Cytoscape graph and matching table. Preview a candidate without approving it. **Explain prediction** compares signed contributions when the local ranker and its matching SHAP export are installed.
- **Import CSV** provides two templates, column mapping and a validation report. Use de-identified data on a trusted machine. Local API reads are open. **Try Sample Dataset** loads six synthetic examples. **AI Compatibility** checks mapped fields, receipt assumptions, model versions and drift. Eligible imports can use Isolation Forest and XGBoost with live SHAP explanations. Rules remain available on every valid import. Uploads never enter training. See [CSV limits and archival](docs/guide.md#import-local-csv-files).
- **QueryMind → Explore historical trials** opens a read-only comparison. On a fresh installation run `make generate ORDERS=10000` and `make benchmark` after `make demo` to collect real measurements. Visitors can inspect those results without entering a credential.
- **Research → Explain predictions** shows separate synthetic validation examples for ranking, anomaly detection and runtime prediction. [Reproduce the SHAP export](docs/reproduction.md#explain-the-saved-models). The core workflow runs with no research artifacts.

### Optional CSV inference

With a trusted S07 run already installed, run `make explain`, `make csv-models` and `make web`. Upgrade an existing database with `make migrate` and restart the API. Open **Import CSV → Try Sample Dataset → Preview CSV** with the local operator token. Expand a model to see its requirements. The two live models offer advice only. Missing exports leave deterministic reports available. QueryMind measurements and offline GraphSAGE evaluation remain separate.

See the [inference API](docs/architecture.md#csv-inference-api), [model requirements](docs/architecture.md#receipt-model-requirements) and [drift checks](docs/architecture.md#drift-checks).

## How it works

| Component | Design |
|---|---|
| [Reports](contracts/queries.sql) | FastAPI binds parameters to three fixed PostgreSQL queries. Each report pins the dataset, version and UTC interval. Money is stored in integer paise. |
| [DataDNA and ProofDB](docs/architecture.md#reconstruction) | Detect retries and conflicts, build a graph of eligible orders, then enumerate collision-free assignments. An incomplete search withholds exact bounds. |
| [Review and restore](docs/architecture.md#review-and-restore) | Lock the current version, recheck evidence and append the decision and audit event in one transaction. Restore creates another version. |
| [QueryMind](docs/guide.md#benchmark-an-index) | A worker compares fixed indexes in a separate PostgreSQL lab. It checks complete results including repetitions, then measures median and p95 latency, write overhead and index size. |
| [Dashboard](apps/web/src) | React and TypeScript present the SQL, alternatives, reviewer timeline and research results. The interface supports keyboard navigation and six themes. |

## What the experiments showed

| Question | Measured result | Limitation |
|---|---|---|
| Which receipt should we check first? | On 117 ambiguous synthetic cases, the guaranteed-reduction policy removed **70.85%** of interval width with one check versus **51.46%** for random selection. | It abstained on 24 collisions. At three checks, largest-first removed more uncertainty. The app now [looks two checks ahead](docs/evaluation.md#two-check-follow-up), measured separately on new seeds. |
| Does graph learning help? | On 256 synthetic receipt masks, GraphSAGE achieved mean reciprocal rank **0.7370** versus **0.7347** for nearest time. | Nearest time had slightly higher top-1 accuracy, 48.44% versus 48.25%. |
| Does an index always help? | Indexed reads were faster in **50 of 60** reserved PostgreSQL comparisons. | Ten were slower. Read gains can also come with unacceptable write costs. |

[Read the evaluation protocol and per-source results](docs/evaluation.md). Interval reduction measures how much uncertainty a check removes. An exact answer is correct only when it also matches independent truth.

## Research datasets

The offline experiments use seeded synthetic data, Olist payments, Stanford RelBench Formula 1 records and authorized SAP SALT training tables. Tasks differ by source. SALT contributes SQL workloads only. The release excludes raw records, private labels, model checkpoints and local credentials.

- [Data sources, licenses and access](docs/datasets.md)
- [Reproduction guide](docs/reproduction.md) · [Classical baselines](docs/validation.md#classical-baselines) · [CPU GraphSAGE](docs/validation.md#graphsage)
- [Installation and troubleshooting](docs/guide.md) · [Testing and packaging](docs/guide.md#testing-and-packaging)

Developed by [Bavneet Singh Chhabra](https://github.com/bavneetchhabra) as a Computer Science Engineering major project.
