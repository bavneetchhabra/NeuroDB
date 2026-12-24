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
