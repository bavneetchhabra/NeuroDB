# Reproducing the experiments

Start from the [project setup](guide.md). Run all commands from the repository root. The application works without this optional research environment. Use the frozen selection and saved reports when auditing a completed experiment.

## Research datasets

Open **Research** in the workspace to inspect available sample sizes and training status. Follow [the source guide](datasets.md) to download verified Olist and Stanford RelBench inputs, prepare separate clean and masked copies, check PostgreSQL compatibility and build the aggregate view. SAP SALT requires publisher-authorized access. Normal setup and CI work offline from these sources. QueryMind measures SQL performance now. Research displays local training history and validation results after fitting the baselines.

For local academic research, review the [source restrictions](datasets.md) first. After `make demo` and `make test`, use Python 3.12 or 3.13 with curl and the pinned research dependencies.

```sh
python3.13 -m venv .venv-research
.venv-research/bin/python -m pip install -r experiments/requirements.txt
make research
make browser
```

Use `make research RESEARCH_PYTHON=/path/to/python` with an existing compatible interpreter. This downloads permitted inputs on a cache miss, reproduces seeds 42, 73 and 101, checks temporary tables, runs six measured lab trials, rebuilds Research and audits the export. Use `make research-audit` to rebuild and recheck existing evidence without starting new trials. In Research, switch the seed to compare split counts and masks. Each seed is a replicate of a source. Do not sum the real-world rows across seeds.

## Classical models

After the research setup above, leave the PostgreSQL lab idle and run these commands.

```sh
make runtime-grid
make real-grid
make train
make train-replay
make browser
```

Open **Research**, select a seed and expand the validation comparisons and training curves. In **City total**, inspect the evidence to see the model rank beside each eligible order. With no local ranker the same report shows **Rules only**. All model scores are advisory. See [the baseline results and reproducibility guide](validation.md#classical-baselines) for the exact split policy, artifact locations and limitations.

`make real-grid` measures the Olist and RelBench F1 workloads in the isolated lab. It resumes from checked local results. In **Research**, compare each QueryMind model with its template median and planner-cost baseline. Smaller errors mean closer predictions. The benchmarks do not change indexes on the main database.

**Optional SAP SALT** requires personal approval through the [publisher’s access form](https://huggingface.co/datasets/SAP/SALT). For browser access, follow the [two-file download and import instructions](datasets.md#optional-authorized-import). For a command-line download, sign in using the project environment after receiving access.

```sh
.venv-research/bin/python -m pip install -r experiments/salt-requirements.txt
.venv-research/bin/hf auth login
make salt
```

Keep the token in the local login prompt. Once the files are verified, `make salt` reuses local copies. In **Research**, check SAP SALT for document and line-item counts. Expand **QueryMind · SAP SALT runtime** to compare measured prediction errors. The official SAP test data stays excluded.

## GraphSAGE on CPU

After publishing the baseline models, use the same research environment. This command sequence checks the frozen candidates, trains six small PyTorch Geometric networks, validates the selected models, rebuilds Research and repeats training to check reproducibility.

```sh
.venv-research/bin/python -m pip install -r experiments/graph-requirements.txt
make graph-check
make graph
make graph-replay
```

For an existing run, use `make graph-audit` to verify saved models and `make research-audit` to rebuild the UI. Open **Research**, select seed 73, then expand **Validation metrics** and **GraphSAGE epoch history**. Each bar compares one method across three seeds. Details show the chosen seed. The offline defaults are GraphSAGE for synthetic receipts and XGBoost for F1 constructors. The live report retains its advisory baseline scorer. See [the graph measurements and reproduction guide](validation.md#graphsage) for the full protocol, model paths and limitations.

## Blind evaluation and export

After freezing the graph comparison, run `make evaluate`. It loads the scorer, audits the frozen selection, scores the observed inputs and opens the test labels once. Use `make evidence` for subsequent report builds. For an interrupted first run, preserve the original selection and sealed ledger and follow the [recovery steps](evaluation.md#reproduce-or-audit). Both commands audit the production web bundle. See [blind evaluation methods, results and limitations](evaluation.md).

Open **Research → Blind evaluation**. Change the budget from one check to three, inspect **Two possible worlds** and expand **Held-out results by source**. Open the printable report to save a PDF, or download JSON and the measurements CSV. Files live in the ignored `artifacts/s09/runs/<id>/report/` directory. `make browser` also saves the PDF in `artifacts/s09/`. The report requires the verified research artifacts. The teaching demo works without them.

For a specific SQL run choose **City total → Analyze payments → Download run evidence**. This separate snapshot contains the pinned query, findings, benchmark jobs, versions, assumptions and integer paise. It does not contain blind answers. Keep run exports local because they contain record-level evidence.

## Explain the saved models

Use a trusted local S07 run with the frozen observed inputs and the measured runtime grid still present. From the repository root run

```sh
.venv-research/bin/python -m pip install -r experiments/requirements.txt
make explain
make csv-models
make research-audit
```

The export uses SHAP 0.50.0 TreeExplainer with tree-path-dependent background weights. It verifies saved checksums before reading the local sklearn pipeline. Never substitute an externally supplied joblib file. No training, test labels or additional model selection are needed. The script checks feature order, fixed candidate masks and validation runtime rows. Missing inputs fail the optional export while the application continues to serve reports. Regenerate after changing the published models. Build-time data is accepted only for the same published run ID.

- Ranking uses lag minutes, candidate count, minutes after nearest, spread minutes, order hour and log paise. API inference uses float32 split inputs. It drops the classifier intercept because comparisons only need differences. The base is shifted by the same constant. A six-feature exact coalition calculation uses saved child cover to average unknown branches. Each live output must match the run’s stored score. Export compares every validation contribution with TreeExplainer. Results are raw relative scores.
- Runtime effects sum on the log1p scale. Undo the transform once on the combined output and clamp at zero to recover milliseconds. Use the measured median for comparison. No improvement estimate comes from these effects.
- Anomaly effects explain expected isolation path length on standardized features. Displayed feature values precede scaling. With training sample size n the higher-is-more-anomalous score is 2 raised to minus the path length divided by the expected unsuccessful search length for n. This nonlinear transformation precludes summing the same contributions directly in score space.

**Research → Explain predictions** shows the first six synthetic pair and anomaly examples and the synthetic validation runtime set. Global bars use mean absolute contributions over all validation inputs for that model. A waterfall accumulates contributions in training column order. Select any bar to inspect its input and signed effect. Download an example with **Export explanation**. The public-facing local interface receives no raw IDs or real-source examples in these exports. GraphSAGE would require relation-aware subgraph masks, checks on removed edges and fidelity tests against the original logits. This implementation makes no GraphSAGE attribution claim.

### Export receipt models for imports

`make csv-models` reads the published synthetic seed 42 checkpoints and frozen inputs, validates checksums and feature order, compares the numeric forest with sklearn and its local explanations with SHAP, and writes two ignored files under apps/api/neurodb. The reference includes training-only summaries, model versions, feature order and a preprocessing fingerprint. The forest contains numeric splits, path corrections, training cover and scaler parameters. Only use trusted locally produced research files. A checksum guards against accidental changes and assumes a trusted manifest. Regenerate these exports and the SHAP assets when changing models or preprocessing. See [model requirements and drift checks](architecture.md#receipt-model-requirements) and [try a synthetic import](guide.md#try-a-synthetic-import).
