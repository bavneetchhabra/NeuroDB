# NeuroDB · Quick start

Run these commands from the NeuroDB directory. Start with the [Python example](#independent-teaching-example) if Docker is unavailable.

## Run the dashboard and API

From the project root use Python 3.12 or newer, Make, Node.js 24 with npm, and a running Docker engine with Compose supporting --wait. Install Google Chrome for browser checks. Docker supplies Python 3.12 and PostgreSQL 17. The first build downloads images and pinned dependencies.

```sh
make setup
make test
make demo
make browser
curl http://127.0.0.1:8000/api/v1/health
curl http://127.0.0.1:8000/api/v1/datasets
```

Open [NeuroDB](http://127.0.0.1:8000/) in Chrome. FastAPI serves the built React app and API together on loopback. The browser needs no external fonts, scripts or data. Schibsted Grotesk ships with its [OFL license](../apps/web/public/Schibsted-Grotesk-LICENSE.txt). The [API explorer](http://127.0.0.1:8000/docs) shows the running schema.

Setup generates private passwords once. Keep .env paired with the database volume. The first database startup creates five restricted roles for migrations, seed imports, reports, review decisions and job processing. Only the API port is published on loopback. Health returns 503 until migration. Demo runs up, migrate and seed in order. Inspect the UUID and version, run make seed again and compare. Then run make reset to import a new copy with a different UUID while retaining the original. Stop with make down. Restart with make up.

| Target | Direct shell equivalent |
|---|---|
| setup | `docker compose version && python3 infra/setup.py && docker compose build api && npm --prefix apps/web ci && npm --prefix apps/web run build` |
| up | `docker compose up -d db api worker` |
| migrate | `docker compose up -d --wait db && docker compose exec -T db sh /docker-entrypoint-initdb.d/s05.sh && docker compose run --rm migrate` |
| seed | `docker compose run --rm seed` |
| reset | `docker compose run --rm seed python -m neurodb.seed --fresh` |
| test | `python3 -m unittest discover -s tests -v && docker compose up -d --force-recreate --wait testdb testlab && docker compose run --rm checks` |
| web | `npm --prefix apps/web run build` |
| demo | `make up && make migrate && make seed` |
| browser | `npm --prefix apps/web test` after demo |
| review-browser | `make web && sh infra/check-review.sh` with Chrome and a free loopback port 8015 |
| down | `docker compose --profile checks down` |

On Windows with Docker Desktop, use a WSL2 shell with Docker integration and install Python, Make, Node and Chrome inside that environment. The commands above and the [Makefile](../Makefile) then use the same paths. For native PowerShell 7, replace `python3` with `py -3` in the direct commands. For the demo run the up, migrate and seed rows in order. Use WSL2 for the shell-based review and optional research workflows. The Windows steps are untested.

The checks service expects an empty disposable testdb on temporary storage. Recreate it with the test command on each run. The development database uses a separate persistent volume. Playwright uses installed Chrome against the running demo. Browser tests append ordinary local report runs. Browser screenshots go to ignored `artifacts/s07/` and lab screenshots to `artifacts/s06/`. Run `make web` after changing the frontend. For development, `npm --prefix apps/web run dev` serves Vite on loopback and proxies the API to port 8000.

The web build checks `apps/web/public` before copying it. Keep only the font license there and, for a research build, the current run’s three generated evidence files. Move unrelated files outside the web directory. For an incomplete current report, restore the verified run and use `make evidence`. Run `node --test apps/web/public-checks.mjs` after setup to exercise both build modes without a running API.

![Campus Store report showing the joined Pune total and the value of two unlinked captures](images/city-report.jpg)

## Explore the report

1. Drag the lens over **trust**. Focus the lens and use arrow keys to move, Shift to move farther and Home or Enter to reset. Use the palette to switch themes and reload to check persistence. The SVG backdrop distortion targets Chrome. Other browsers may use the lightweight frosted lens.
2. Click **Open report**. For Campus Store, keep 12 November 2026 through midnight on 13 November UTC. The end is excluded. Pune shows ₹10,000. The two unlinked payments worth ₹1,600 could belong to different cities, so adding that amount to Pune would be unjustified.
3. Choose **By city**. Bengaluru shows ₹800 from two linked captures. Choose **Merchant ledger** to see three linked payments, including both repeated ₹400 entries. The observed join preserves both. Select Analyze payments to inspect the retry evidence.
4. Use **SQL preview** to inspect the exact fixed query. Switch to **Results** and follow the run ID for saved JSON. An initial report loads when you enter the workspace or switch templates. After editing filters, press **Run report**. The server pins each run to its dataset and version. Commands never accept arbitrary SQL.

## Reconstruct the total

1. Choose **City total → Pune → Analyze payments** on the November teaching case. The observed join included three of five payments before the city filter. Captures total ₹12,400. Matching the repeated provider record once leaves ₹12,000.
2. Expand **Source evidence**. P2 could pay either of two Pune orders. P3 could pay a Pune or Bengaluru order. P5 repeats P4 exactly. The original five captures stay intact.
3. Choose **ProofDB · Scenarios**. Compare the four mappings. Each sums to ₹12,000. Pune can be ₹11,000 or ₹11,600. Those are the only Pune values here. Click **Back to observed** to return to ₹10,000.
4. Try **By city** or **Merchant ledger** and analyze again. City ranges belong to specific mappings. Adding both city maxima would count the same money twice.

The solver pins existing links, builds a graph of payments competing for orders and searches each connected group, trying the fewest options first. The server stores the complete set of local matches and constructs global pages on demand. A group with over 256 combinations is solved as a minimum-cost assignment, which gives the same exact range without listing its mappings. Reports with such a group or with over 20 ambiguous payments show the range but no mapping list or count. The time budget still applies. Set `ANALYSIS_SECONDS` to a positive number up to 2 in the local .env to shorten the budget. Recreate the API with `make up` and use a new report. A timeout, conflict or infeasible case requires investigation.

Two linked payments with the same merchant and amount may fit each other's orders. DataDNA reports them as a possible swap. Inside one report a swap moves equal amounts, so every city total stays the same and the bounds remain available. If one payment falls outside the report interval and the orders are in different cities, a swap could move the total. ProofDB then withholds the affected cities only. The merchant ledger lists each city a swappable payment could belong to.

See [the run API](../contracts/openapi.json) and [analysis schema](../contracts/analysis.sql). For an existing checkout run `make setup && make demo` after pulling, then `docker compose restart api` if an old API process is still running. Run `make test` for the independent oracle and disposable PostgreSQL tests, and `make browser` for Chrome.

## Play the One Receipt Challenge

1. Open [NeuroDB](http://127.0.0.1:8000/) and choose **Try the challenge**. The default Campus Store report shows ₹10,000 observed in Pune. You can also start from **City total → Challenge** on a report you have already run.
2. Press Tab to reach **P2** and Enter to check it. Both eligible orders, O2 and O3, are in Pune. Knowing which order received ₹1,000 leaves the same ₹11,000–₹11,600 range. Compare the two worlds. P2 stays on O2 and the highlighted P3 link changes city.
3. Choose **Replay**, then **P3**. The demo receipt says O4, so Pune totals ₹11,600 under the matching rules. Choose **What if P3 → O5?** to see the hypothetical ₹11,000 outcome. Either answer settles the city total even while P2 has two possible links.
4. Choose **New blind case** for four shuffled payments. Each side gets one check against the same starting case. **Replay** repeats that case. **Use report case** returns to your pinned data. **Back to report** leaves the analysis without approving a change.

The score measures how much uncertainty a receipt removes even under its least helpful feasible answer. The service compares these guarantees before using any receipt answer. If no single receipt has a positive guarantee, it suggests the receipt that guarantees the most after a best second check. If two checks cannot guarantee progress either, it suggests the largest average reduction and says that this is not a guarantee. A tie goes to the first payment ID in lexical order. Results are conditional on the matching rules and an accurate receipt.

## Approve and restore a change

The local reviewer uses REVIEWER_TOKEN from the ignored .env file. OPERATOR_TOKEN authorizes QueryMind trials, CSV previews, imports and archival. Keep both private. Enter credentials only in the password field. Reasons and evidence references appear in history.

1. Use **City total → Pune → Review** on the original teaching case. Select P3 and **Approve**, then O4. The proposed join moves from ₹10,000 to ₹10,600. P2 remains unlinked, so the full conditional total of ₹11,600 is still a separate result.
2. Enter a synthetic receipt reference, a reason and the reviewer token. Choose **Approve change** to rerun the report on the new version. Approving P5 instead excludes only the retry. The original capture remains intact. **Defer** leaves a finding open and **Reject** closes that finding. Both leave the head unchanged.
3. Open **Timeline**, compare the original and approved versions and follow the original run link. Choose version 0, enter a restore reason and token, then restore. This creates another version. The previous decisions and runs remain available.
4. For a repeatable rehearsal without changing demo versions run `make review-browser`. It uses an isolated temporary PostgreSQL instance. Run the original challenge on an unmodified teaching dataset. Use `make reset` to add another dataset if needed.

## Import local CSV files

1. Select **Import CSV**, download the orders and payments templates, then drop or browse for two UTF-8 comma-separated files. Filenames remain in the browser. Use an operator credential from the local .env. Do not use confidential data on a shared machine.
2. Choose **Preview CSV**. The first five records, inferred types and counts appear before the mapping. Check automatic matches, override columns, then choose **Validate mapping**. The server repeats validation when importing. The UI lists up to 25 errors and marks bad sample cells.
3. Orders require order_id, merchant_id, amount, currency, city and ordered_at. Payments require payment_id, merchant_id, transaction_reference, amount, currency and captured_at. The payment order_id may be absent or blank. A supplied unknown ID remains observable as a conflict. Keep timestamps such as `2026-02-01T13:30:00+05:30` or `2026-02-01T08:00:00Z`. Use positive INR amounts in rupees with up to two decimals.
4. Each file allows 1 MiB, 5,000 data rows, 32 columns and 128 characters per cell. Source IDs use up to 64 ASCII letters, digits, dots, hyphens, underscores or colons, starting with a letter or digit. Duplicate primary IDs, formula prefixes and control characters fail validation. To bound dense inputs the validator also caps eligible time-window pairs at 50,000 and repeated merchant references or repeated order targets at 256.
5. Name the dataset and choose **Import and analyze**. The initial report covers at most 31 UTC days. Choose **Analyze payments** to compute the proof. The templates produce ₹500.50 joined for Pune and a conditional ₹500.50–₹1,200.50. Switch templates for the grouped report and ledger. **Load interesting example** tests a flagged payment against its actual day. The automatic search is limited to 50,000 rows per table.
6. Imported challenges use hypothetical receipts. The initial answer is the first feasible order ID for the visitor’s choice. Alternative answers are available after selection. Actual review requires independent evidence and the reviewer credential. Versioned city reports compare the original join with the approved join over identical parameters. After an approval, **AI Compatibility** rechecks the models on the corrected version and states which corrections it includes. Before this release, reports on corrected imports used rules only. Run a new report to get model advice.
7. To retire the selected import, return to **Import CSV → Remove current import**, enter the operator token and exact display name, check the selected UUID and choose **Archive dataset**. The API checks the UUID and head version and rejects active jobs. This removes access through the app. It retains the source and audit history on disk. There is no permanent erasure or unarchive command.

## Explore the graph

Choose **Analyze payments → Explore relationships**. Search an exact payment or order ID or focus a finding. Up to six payments appear per page. On phones choose a payment or show its neighborhood. Drag nodes, zoom, fit, reset or enter fullscreen. Toggle labels in the legend to filter the canvas. The table stays available without the canvas and selects payments by keyboard. Solid edges show stored relationships. Dashed edges show missing or proposed links. Review overrides are marked approved. An exact retry points to its retained capture. Candidate scores never remove options.

Select a world from the current ProofDB page. Select P3, preview O4 and then O5, and compare the Pune bounds. Neither preview changes stored assignments. For a new page of worlds, use **ProofDB · Scenarios** below the graph. Exact previews need a complete city proof. Other reports still provide the relationship view.

## Benchmark an index

The lab is a separate disposable PostgreSQL container with no published port.

1. Run `make generate` for a 10,000-order synthetic snapshot. Change scale with `make generate ORDERS=50000 SEED=73`. A repeat uses the same dataset ID. The teaching fixture is for functional demonstrations only.
2. Refresh the dashboard, open a report, choose the generated dataset and run the report with the desired interval. Select **QueryMind** from the sidebar or open **Menu** on a phone. Use Tab to reach a report or tool, Enter to select it and Escape to close the drawer.
3. Enter the local OPERATOR_TOKEN from .env. Start a trial, watch progress or cancel. Compare warm medians, p95, baseline placebo, insert cost, storage and both plans. The operator token stays in the open view. A recommendation never deploys an index.
4. Run `make benchmark` for Q1, Q2 and Q3 against the latest generated dataset. Each job saves JSON under artifacts/s06. Run `make lab-browser` for Chrome at desktop, tablet and phone widths. `make test` uses temporary testdb and testlab only.
5. Inspect `docker compose logs worker` after a failure. A stopped worker marks interrupted jobs failed on restart. Retry as a new job. Use `make down` to remove the disposable lab while retaining the main snapshots volume. Keep .env private.

## Independent teaching example

Open this folder in your editor or terminal. Use Python 3.12 if available. On Windows replace `python3` with `py -3`. From the folder containing this guide run

```sh
python3 starter/demo.py
python3 starter/demo.py --p3 O4
python3 starter/demo.py --p3 O5
python3 -m unittest discover -s tests -v
```

A join reports INR 10,000 for Pune. The receipts support four possible mappings, with Pune between INR 11,000 and 11,600 under the toy rules. P2 is a larger payment but goes to Pune in either case. Checking P3 settles the Pune total. No data on disk changes. To see all combinations run `python3 starter/demo.py --json`. Use the letter O in order IDs.

## Troubleshooting

- If the API is unavailable, check `docker compose ps` and `docker compose logs api`, then run `make demo` to apply migrations and seed the fixture.
- If a prior review changed the report, use `make reset` and choose the new version-zero snapshot.
- **Rules only** is expected on first launch. For optional model training follow the [reproduction guide](reproduction.md).

## Testing and packaging

Run the portable suite with Python 3.12 or newer. The database suite creates isolated PostgreSQL test services. Start the demo before browser checks and install Chrome locally.

| Command | Coverage |
|---|---|
| `python3 -m unittest discover -s tests -v` | Reference fixture, solver, model inputs, evidence integrity and packaging |
| `make test` | Portable suite, migrations, permissions, API contracts, transactional review and lab isolation |
| `make browser` | Static asset checks and Chrome flows at desktop, tablet and phone sizes |
| `make review-browser` | Reviewer actions, retries and restore using a temporary database |
| `make generate` then `make lab-browser` | Trial progress, result inspection and cancellation |
| `make evidence` | Optional [replay of completed research](evaluation.md#reproduce-or-audit) |

`make release` reads a clean Git commit and creates a source ZIP and SHA-256 file under `artifacts/s10/`. It checks approved paths, screenshot digests, required source files and known credential patterns. Review changes before sharing. Keep local credentials, datasets, weights and private evaluation files outside the repository.

See the [CI workflow](../.github/workflows/foundation.yml), [architecture](architecture.md) and [research setup](reproduction.md).

## Read the benchmark dashboard

Choose **QueryMind → Explore historical trials**. Empty history requires a generated synthetic dataset and a measured trial. Historical Q1, Q2 and Q3 entries retain their own dates and filters. Return to the live lab and enter the operator token only to run or cancel a new trial. A successful result includes the fixed SQL, index DDL, configuration, samples and plans in a downloadable JSON file. Review any report before sharing, particularly when its parameters came from an import.

The read timer includes fetching rows. Each side receives two excluded warm-ups and thirty alternating measured pairs. Writes use separate committed batches. Warm buffers and host load affect the result. Use the slider to inspect each pair, P50 and nearest-rank P95, eight equal-width histogram bins or incremental index storage. Standard deviation uses all thirty observations as the measured population. Speedup is baseline median divided by indexed median. The break-even estimate covers index construction alone. Planner cost has an arbitrary scale. The instrumented plan is a separate execution, and nested node times overlap. The runtime model chart compares saved pre-execution predictions with their matching synthetic validation medians, independently of the selected job.

## Ninety-second walkthrough

From **Open report**, select **90-second tour**. Spend 20 seconds comparing the observed total with omissions, 35 exploring payment P3 and its order alternatives, and 35 choosing a receipt and interpreting the remaining range. The steps advance manually. Use **End tour** at any time. The tour reads Campus version zero and creates a pinned run without changing the head.

An honest failure example is P2. Checking it can identify an order yet leave the whole Pune interval unchanged. Both eligible orders lead to the same city. A second failure is an incorrect receipt that excludes the true world. A narrower interval alone cannot establish truth.

### Full local acceptance pass

Use `make test` on disposable PostgreSQL, `make web`, `make demo` and `make browser`. For the additional model-enabled Chrome suite, first publish S07, run `make explain` and `make web`, generate the 10,000-order seed 42 workload and collect all three synthetic trials. Run `make upgrade-browser` with an original Campus Store at the default selection. This uses the two synthetic templates, creates and archives test imports, checks the graph, example finder, SHAP export, tour, history and plans, and writes screenshots to ignored artifacts/upgrade. Use `make review-browser` for the separate disposable approval stack. Use `make lab-browser` to exercise live synthetic trials including cancellation. Each measurement is local and can vary between runs.

## Try a synthetic import

1. Open **Import CSV**. Select **Compatible receipts** and **Try Sample Dataset**. Use the download controls to save either synthetic file. The original two-row template remains available for learning the mapping workflow.
2. Enter the operator token locally, choose **Preview CSV** and inspect the detected fields. Choose **Validate mapping** after edits. For personal files, verify both amount units and the payment business process. The default unconfirmed domain keeps rules only.
3. In **AI Compatibility**, expand each model and the distribution comparison. Select Automatic, Rules only or Hybrid. Hybrid requires at least one supported checkpoint. Missing references require the local [model export](reproduction.md#explain-the-saved-models).
4. Choose **Import and analyze**. Open **Review anomaly scores**, select a payment and choose **Explain anomaly**. Negative path effects increase isolation. Look for independent evidence before drawing a conclusion.
5. Choose **Analyze payments → Explore relationships**. Select a missing-link finding with ranked options and use **Explain prediction**. Compare the two order margins and their signed feature differences. Check the separate ProofDB range before considering any review decision.
6. Archive the example after the demonstration. Repeat with **Incompatible** to see why Hybrid is unavailable. For a machine-checked walkthrough use `make csv-browser` on a model-enabled local stack.
