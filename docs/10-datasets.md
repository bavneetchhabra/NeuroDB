# 10 · Real and synthetic data

S06.5 follows the S06 PostgreSQL lab and precedes any S07 fit. The repeatable gate runs with `make research`. This milestone owns the connection between each licensed release, the task it can support, the observed inputs and the offline evaluator. The local Campus Store experience must keep working without internet access or third-party datasets.

## Source register

Rechecked on 24 December 2026. [The source registry](../experiments/sources.json) pins revisions and file digests. This project uses the following releases for local, non-commercial academic research. Keep source credits, license links, a description of transformations and usage restrictions with derived data. Review redistribution rights, including ShareAlike obligations, before sharing derivatives or weights. Do not commit source rows or model files.

### Olist Brazilian E-Commerce

[Olist on Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) identifies release 2 as [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). [Kaggle metadata](https://www.kaggle.com/api/v1/datasets/view/olistbr/brazilian-ecommerce) and the archived CSV headers were checked. The pinned archive digest records the locally retrieved bytes. A change needs a fresh provenance review.

Join orders to payments by order_id. Require unique orders, a unique (order_id, payment_sequential) per payment and valid order references. Convert decimal payment_value to integer BRL centavos. Preserve installments and multiple payments as business observations. Keep the nine zero-value rows in the original archive and exclude them from this positive-value experiment. Ignore customer names, coordinates, free text and review content.

The source lacks independent payment capture timestamps and a single payment-level seller. Order purchase day supports splitting and exploratory analysis only. It is derived through the hidden order link and is forbidden as a payment-side feature or candidate filter. Avoid seller IDs inferred through the missing join. No substitution of order approval time for capture time, no currency relabeling and no forced 30-minute rule.

Suitable tasks include grouped payment anomaly experiments and offline SQL workloads. For link ranking, first validate an independent order-side candidate pool using visible information available at the chosen prediction point. Measure candidate recall. If a fair pool cannot be defined, record the task as unsupported. Never add back the true order.

### SAP SALT

[SAP's repository](https://github.com/SAP-samples/salt) points to [the gated Hugging Face release](https://huggingface.co/datasets/SAP/SALT). The [dataset metadata](https://huggingface.co/api/datasets/SAP/SALT) declares CC BY-NC-SA 4.0. The repository README also describes CC BY-NC-SA 4.0 except where noted. The [repository license text](https://github.com/SAP-samples/salt/blob/main/LICENSE) says CC BY-NC 4.0. Keep the distinction in the manifest and check the accepted release terms before importing. The source package excludes the gated files, processed records, row-level predictions and trained weights. The publisher requires login and consent to share account information. The automatic downloader stops before requesting gated files. Never use a mirror to bypass that choice.

Metadata confirms sales documents, sales document items, customers, addresses and a prejoined representation. Start with the normalized tables and the official train/test split. Map document to items, item to customer roles and customer to address only where the release permits it. Validate actual keys, time zones and nullability after authorized download. Exclude personal and address attributes. Keep the joined representation out of masked tasks to avoid duplicate answer columns.

Candidate tasks include enterprise field completion, relational classification and SQL joins. Payment terms alone cannot establish that a payment was captured. [RelBench rel-salt](https://huggingface.co/datasets/stanford-star/relbench-v2-extra/blob/main/rel-salt/manifest.yaml) and SAP SALT belong to one source family. Never treat one as an independent test of the other.

#### Optional authorized import

The public [revision metadata](https://huggingface.co/api/datasets/SAP/SALT/revision/e7ea0258c0d78fb337e6a1af11fa96e8baf06fe8?blobs=true) supplies the SHA-256 digests in `experiments/sources.json`. The importer reads only `I_SalesDocument_train.parquet` and `I_SalesDocumentItem_train.parquet`. It leaves the official test release, customer, address and prejoined files alone. The 2026-12-24 run verified both authorized files against these hashes. Only aggregate results are included here.

Complete the setup in [the reproduction guide](reproduction.md#research-datasets) first. If you accept the publisher’s terms, obtain access using your own Hugging Face account. Use the local login prompt for a read token with access to SAP/SALT. Keep credentials out of project files and chat.

```sh
.venv-research/bin/python -m pip install -r experiments/salt-requirements.txt
.venv-research/bin/hf auth login
make salt
```

For website access, sign in through your browser and save the two training files, [sales documents](https://huggingface.co/datasets/SAP/SALT/resolve/e7ea0258c0d78fb337e6a1af11fa96e8baf06fe8/I_SalesDocument_train.parquet?download=true) and [document items](https://huggingface.co/datasets/SAP/SALT/resolve/e7ea0258c0d78fb337e6a1af11fa96e8baf06fe8/I_SalesDocumentItem_train.parquet?download=true). With the authorized original files already on disk, you can skip terminal login. Point the importer at the folder containing both files.

```sh
.venv-research/bin/python -m experiments.salt --local "$HOME/Downloads"
make salt
```

The importer checks the hashes, preserves raw files and verifies document IDs, creation dates and unique document/item pairs using the [published schema](https://github.com/SAP-samples/salt/blob/main/images/schema.svg). Missing keys, orphan items, changed bytes and unsupported schemas stop the import. It splits the official training portion at the 80th percentile of creation dates, keeping complete days together. Only the earlier partition supplies lab rows. Each row contains a numeric day offset and item count. The separate SQL split tests predictions on unseen query configurations. The fixed day windows require at least 306 days between the earliest document and the cutoff.

`make salt` runs import, the isolated PostgreSQL workload and local training. A verified cache needs no further download. Research receives aggregate counts and measured validation results only. The normal demo and public-source grids need no Hugging Face login. Run `.venv-research/bin/python -m unittest -v experiments.test_salt` with the optional dependency to exercise the gate and importer on artificial Parquet tables.

### Stanford RelBench

[Stanford RelBench](https://star-project.stanford.edu/relbench/) distributes multiple databases. Apache-2.0 covers the tooling. The [v1 dataset card](https://huggingface.co/datasets/stanford-star/relbench-v1) separates the conversion terms from the upstream data licenses. The [v1 license register](https://huggingface.co/datasets/stanford-star/relbench-v1/blob/main/STATS/databases.parquet) identifies the selected Ergast rel-f1 data as [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/). Recheck every additional database independently.

Use the [rel-f1 manifest](https://huggingface.co/datasets/stanford-star/relbench-v1/blob/main/rel-f1/manifest.yaml) and pinned races, results, drivers and constructors. Check resultId uniqueness, driverId, raceId and constructorId membership and matching race dates. Mask constructor links by complete race. Exclude driver names, demographics, final positions, laps, points and same-race outcomes from training features. Use only historical participation and available pre-race context. Respect the 2005 and 2010 temporal boundaries. This custom task evaluates relational generalization separately from both receipt accuracy and official RelBench leaderboards.

### Synthetic inputs

Keep the deterministic teaching fixture, blind evaluation cases and scale generator separate. Apply the [generation protocol](05-research.md) to independent train, validation and test cohorts. Use the synthetic generator for complete payment truth, collision tests and controlled stress. For a comparable Olist anomaly experiment restrict both branches to shared observable fields, equivalent injected error definitions and equal review budgets. Use a source-specific baseline when a shared task is impossible.

## Single-seed source checks

Use a local Python 3.12 or 3.13 environment with curl and the separately pinned Parquet reader. The Olist reader uses only the standard library. Run from the project root. No dataset download runs during normal setup or CI.

```sh
python3 -m venv .venv-research
.venv-research/bin/python -m pip install -r experiments/requirements.txt
.venv-research/bin/python -m experiments.download olist
.venv-research/bin/python -m experiments.download rel-f1
.venv-research/bin/python -m experiments.prepare olist --seed 42
.venv-research/bin/python -m experiments.prepare rel-f1 --seed 42
.venv-research/bin/python -m experiments.explore --seed 42
.venv-research/bin/python -m experiments.dashboard --seed 42
make web
make test
.venv-research/bin/python -m experiments.check_postgres --seed 42
```

Downloads reuse only verified bytes. Preparation refuses to overwrite a previous seed. To repeat an existing audit run only the dashboard and PostgreSQL checks. For another replicate prepare both sources with another seed. Installation on Windows uses the environment's Scripts/python.exe. The live dashboard reads only aggregate counts at build time. Rebuild after publishing.

Under ignored `artifacts/datasets/<source>/<revision>/`, raw contains original bytes. Each prepared directory contains source counts, clean projections, separately masked observed copies and private truth. The [temporary PostgreSQL schemas](../contracts/research.sql) represent the observed projections. The check copies only observed files into testdb, validates types and counts, then rolls back. These inputs stay outside the report service and its review credentials.

### Observed local profile for seed 42

| Source | Raw input | Retained rows | Train | Validation | Test | Masked links |
|---|---|---:|---:|---:|---:|---:|
| Olist | 99,441 orders and 103,886 payments | 103,877 | 62,326 | 20,775 | 20,776 | 5,140 |
| RelBench rel-f1 | 1,101 races and 26,080 results | 26,080 | 18,469 | 1,854 | 5,757 | 1,211 |
| Synthetic research-v1 | 10,000 orders and 8,500 captures | 8,584 including retries | 5,196 | 1,658 | 1,730 | 424 |
| SAP SALT | 411,966 documents and 1,916,685 items | 411,966 documents | 329,557 | 82,409 | Official test excluded | No masking |

The SALT projection is shared across seeds. All items linked to a document, all documents had at least one item, and document keys and document/item pairs were unique. The cutoff at 2020-01-13 keeps 1,574,430 items in the earlier partition and 342,255 in the later partition. The median item count per document changed from two to one. The training partition covers 724 active dates in a 741-day span. QueryMind uses its two numeric columns for fixed range queries. Its workload validation measures new query configurations on the earlier partition. The later documents stay outside the SQL lab. No native SAP classification target is evaluated.

Olist has 2,961 orders with multiple positive payments and four orders without a positive payment. The rel-f1 projection validated 857 drivers and 211 constructors. A seeded sample of roughly 5% of groups is masked per split, so row proportions vary. The training partition has a median Olist payment of BRL 98.04 and a median of 25 results per race in rel-f1. Counts and medians describe the inputs. The [S07 report](11-baselines.md) lists the later model validation results separately.

## Full S06.5 run

Use the Python environment above. Start the demo and run `make test` to create disposable testdb and testlab. Then run `make research`. The stages are independently repeatable from the repository root.

| Command with the research interpreter | Output and checks |
|---|---|
| `python -m experiments.freeze` | Verify all pinned bytes, reconstruct real prepared-v1 masks in scratch, compare every digest, then freeze cohort-v2 for 42, 73 and 101. A changed input or prior output stops the run. |
| `python -m experiments.controls` | Freeze 120 independent offline challenge cases and three unseen-merchant splits in synthetic/controls-v2. The separate private file contains receipts and case categories. |
| `python -m experiments.check_postgres --all-seeds` | Validate observed types, counts, missing links and synthetic order membership with temporary tables. Roll back each seed. |
| `python -m experiments.measure` | Use one-off isolated workers for six real training projections. Save successes and failures under artifacts/s06_5/trials. |
| `python -m experiments.dashboard --all-seeds` and `make web` | Build the optional local counts for the Research seed selector. |
| `python -m experiments.evidence` | Check the public count whitelist, web bundle, manifest digests, paired samples, decisions and plans. Export a local experiments.csv from valid measured jobs. |

### Frozen task inputs

Use `experiments.freeze.location(source, seed)` and `verify_frozen` for the selected cohort. In each manifest, sizes, missingness, days, drift, tasks, transformation details and file checksums describe the actual run. Original bytes and prepared-v1 inputs remain unchanged. Never train on a whole cohort directory.

- **Synthetic** uses the research-v1 random stream, separate from the scale-v1 demo even for identical seed numbers. The frozen calendar covers 90 days split at day offsets 54 and 72. Each link, retry or swapped pair stays on one day. The standard observed copy targets 5% missing links with competing unpaid orders, 1% repeated records, 1% same-day plausible swaps and 1% amount changes. Each manifest records achieved counts and rates. Separate 1% and 15% missing-link variants support stress testing. Unseen-merchant controls reserve M19 and M20 for chronological test rows and omit those merchants during training and validation.
- **Shared amount stress** uses only the observed amount, with a tenfold multiplier on a seeded 1% sample per split rounded down. Use shared_observed for Olist and synthetic data. Join event keys only inside the evaluation or training-loss code. Fit transformations separately per source on training data. Compare at the same review budget. Keep BRL centavos and INR paise distinct.
- **Relational inputs** keep masked Olist order links out of the feature projection and omit purchase day entirely. For rel-f1, event, race, driver and constructor keys identify nodes only. Build history strictly before the prediction day. The audit exercises both graph directions, hidden links, sibling groups, future rows, remapped identifiers and shuffled rows. Each model still needs its own feature and split audit before fitting.
- **SALT** and rel-salt remain outside cohort-v2. The opt-in SALT import has its own manifest and supports only the QueryMind document workload. Verified the document and item schema on the authorized release. Each local SALT fit records the manifest digest. The audit checks both file hashes, the date boundary, row counts and item totals before publishing.

### Source-specific QueryMind measurements

The original S06.5 trials use two projections of training rows through stdin. Olist compares a fixed BRL-cent range from 10,000 inclusive to 10,500 exclusive grouped by method, with or without a B-tree on brl_cents. The rel-f1 query counts results by day in 2003, with or without a B-tree on race_day. Neither workload accepts SQL, arbitrary URLs or a target database. The web service keeps Q1–Q3 as its only report templates.

The source worker reuses the marker and cluster checks, lab lock, separate read account, placebo, full ordered row equality and 30 alternating measured pairs. A seeded COPY of 128 training rows measures write cost on each disposable table. These batches differ from the synthetic lab's insert workload. Each source configuration forms one timing group across seeds. Those six replicates check integration. S07 measures separate grids for fitting. Keep all repeats in the same partition. Use the raw logs for diagnostics, never as pre-execution features.

For the S07 regressors, run `make real-grid` after `make research` with the lab idle. The worker accepts only fixed workload keys from [real_workloads.py](../apps/api/neurodb/real_workloads.py). The Olist input contains payment amount and method. The rel-f1 input contains race day. All inputs come from verified training projections. Each source has 52 SQL configurations per seed, including four reserved for S09. A retry checks existing results and runs missing jobs. Use `make train`, `make research-audit` and `make train-replay` to publish and verify the [validation results](11-baselines.md). Local timings and failures stay under `artifacts/s07/real-grid-v1/`.

## S06.5 completion criteria

1. Keep original checksums and a versioned transformation manifest. Check primary and foreign keys, units, missingness, duplicates, joined coverage, cardinalities, time ranges, distributions, exclusions and drift across splits. Record counts before and after cleaning. Treat a malformed or changed file as unavailable.
2. Freeze splits before corruption and fitting. Keep each order, race, linked retry or swap pair in one split. Preserve publisher splits and derive validation from training only. Test unseen entity groups separately. Group all timings of one query configuration together.
3. Persist seeded masks and achieved error rates. Keep raw and clean copies, answer IDs, private truth and any alternative representation of a target away from the app, graph and feature pipeline. Only offline training loss may consume training targets. Evaluator-only labels and test metrics stay sealed until S09. Verify forward, reverse, duplicated and future-edge removal plus row-order and identifier scrambling.
4. Validate staging in PostgreSQL. Prepare approved source-specific lab templates for QueryMind. Actual paired client execution measurements, full result equality, plans and overhead logs are mandatory. Keep failed, timed-out and slower trials. A successful import supplies no timing label.
5. Publish audited aggregate source, revision, license, split counts, masks, eligibility and limitations to Research. Keep access failures visible. Complete the synthetic scale generator and at least three seeds for paired comparisons. Record exclusions for unavailable sources. No mandatory dependency on a gated dataset for the local demo.

## S07 through S10

- S07 fits rule baselines, Isolation Forest and XGBoost on suitable observed inputs. Use training-only encoders and genuinely measured PostgreSQL labels for runtime regression. Compare within-source and cross-source evaluation only on the same task, features, budget and metric. Report missing candidate coverage and uncertainty over seeds.
- S08 trains real GraphSAGE models with time-specific graph slices. Compare against the same classical candidate sets and splits. Keep the stronger validation baseline. No model approves corrections.
- S09 opens frozen held-out partitions once. Separate synthetic data, real records with injected errors and native publisher tasks. Never pool incompatible accuracies. Log run ID, source revision, seed, task, split, sizes, exclusions, model, hardware, epochs, duration, validation history, held-out metrics and failure reason. Preserve negative outcomes.
- S10 checks that Research and exports match the run logs and that missing models, gated sources and offline mode remain usable. Package only code, manifests, instructions and permitted summaries.
