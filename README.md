# NeuroDB

[![Build and tests](https://github.com/bavneetchhabra/NeuroDB/actions/workflows/foundation.yml/badge.svg?branch=main)](https://github.com/bavneetchhabra/NeuroDB/actions/workflows/foundation.yml)
[Quick start](docs/guide.md) · [Architecture](docs/architecture.md) · [API](contracts/openapi.json) · [Evaluation](docs/evaluation.md) · [Related work](docs/related-work.md)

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

Choose **Open report → 90-second tour** for a guided version of the same case. Start from the stored join, compare the possible links, then check a receipt.

## How it works

1. **Report.** One of three fixed SQL queries gives the joined total and counts the payments it left out.
2. **Explain.** NeuroDB counts exact retries once and lists every order each unlinked payment could belong to.
3. **Bound.** It computes the lowest and highest total that fits the evidence, with each order paid once.
4. **Check.** It suggests the receipt that is guaranteed to narrow that range most, looking two checks ahead when one is not enough. If neither is guaranteed to help, it says so.
5. **Correct.** A reviewer approves a link. This saves a new version and leaves earlier reports and the original payments unchanged.

| Part | Design |
|---|---|
| [Reports](contracts/queries.sql) | Each report pins the dataset, version and UTC interval. Money is stored in integer paise. |
| [DataDNA and ProofDB](docs/architecture.md#reconstruction) | Small groups of competing payments are listed in full. Larger ones use minimum-cost matching, which gives the same exact range. An incomplete search withholds the range. |
| [Challenge](docs/guide.md#play-the-one-receipt-challenge) | Compares your receipt with the suggested one and shows two possible worlds. |
| [Review and restore](docs/architecture.md#review-and-restore) | Rechecks the evidence, then saves the decision and audit event in one transaction. Restore creates another version. |

The range is only as good as its rules. A payment must match an order's merchant and amount within 30 minutes. See [how this compares with related work](docs/related-work.md).

## Does it choose the right receipt?

The table shows the average share of the range removed on synthetic cases with an uncertain city total. Higher is better.

| Policy | Blind test, 1 check | Follow-up, 1 check | Follow-up, 3 checks |
|---|---:|---:|---:|
| Random receipt | 51.46% | 49.01% | 98.83% |
| Largest payment first | 45.21% | 42.72% | 98.89% |
| One-check guarantee | **70.85%** | 69.26% | 79.31% |
| Two-check look-ahead, used now | Not tested | **76.85%** | **100.00%** |

The blind test had 117 such cases. It showed that the one-check policy can get stuck, so the app now looks two checks ahead. That change was measured on 290 new mixed cases. It is not a second blind test. In a harder set of crowded cases, 34.05% were still unresolved after three checks. [Read the full protocol and results](docs/evaluation.md).

## Supporting work

These parts surround the receipt workflow. The models and index tests cannot change a total or a range, and the demo runs without them.

| Part | Question | Result |
|---|---|---|
| [Ranking models](docs/validation.md#classical-baselines) | Can a model suggest the right order? | On 256 hidden links, GraphSAGE scored a mean reciprocal rank of **0.7370** against **0.7347** for picking the nearest time. Nearest time was slightly better at first choice, 48.44% versus 48.25%. |
| [QueryMind](docs/guide.md#benchmark-an-index) | Does an index always help? | Reads were faster in **50 of 60** reserved PostgreSQL comparisons and slower in ten. Write costs can outweigh the gain. |
| [CSV import](docs/guide.md#import-local-csv-files) | Can it analyze other data? | Two mapped files produce the same reports and ranges. A compatibility check decides whether the optional models may advise. |

The models were studied on synthetic data, Olist payments and Stanford RelBench Formula 1 records. SAP SALT supplied SQL workloads only. Imported files never enter training. Local API reads are open, so import only de-identified data on a trusted machine. The release excludes raw records, private labels, model checkpoints and local credentials.

## Documentation

- [Installation, walkthrough and troubleshooting](docs/guide.md) · [Architecture](docs/architecture.md) · [API](contracts/openapi.json)
- [Related work](docs/related-work.md) · [Evaluation](docs/evaluation.md) · [Model validation](docs/validation.md)
- [Data sources, licenses and access](docs/datasets.md) · [Reproduction guide](docs/reproduction.md) · [Testing and packaging](docs/guide.md#testing-and-packaging)

Developed by [Bavneet Singh Chhabra](https://github.com/bavneetchhabra) as a Computer Science Engineering major project.
