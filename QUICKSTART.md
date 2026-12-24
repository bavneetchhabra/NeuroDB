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

Open [NeuroDB](http://127.0.0.1:8000/) in Chrome. FastAPI serves the built React app and API together on loopback. The browser needs no external fonts, scripts or data. Schibsted Grotesk ships with its [OFL license](apps/web/public/Schibsted-Grotesk-LICENSE.txt). The [API explorer](http://127.0.0.1:8000/docs) shows the running schema.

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

On Windows with Docker Desktop, use a WSL2 shell with Docker integration and install Python, Make, Node and Chrome inside that environment. The commands above and the [Makefile](Makefile) then use the same paths. For native PowerShell 7, replace `python3` with `py -3` in the direct commands. For the demo run the up, migrate and seed rows in order. Use WSL2 for the shell-based review and optional research workflows. The Windows steps are untested.

The checks service expects an empty disposable testdb on temporary storage. Recreate it with the test command on each run. The development database uses a separate persistent volume. Playwright uses installed Chrome against the running demo. Browser tests append ordinary local report runs. Browser screenshots go to ignored `artifacts/s07/` and lab screenshots to `artifacts/s06/`. Run `make web` after changing the frontend. For development, `npm --prefix apps/web run dev` serves Vite on loopback and proxies the API to port 8000.

The web build checks `apps/web/public` before copying it. Keep only the font license there and, for a research build, the current run’s three generated evidence files. Move unrelated files outside the web directory. For an incomplete current report, restore the verified run and use `make evidence`. Run `node --test apps/web/public-checks.mjs` after setup to exercise both build modes without a running API.

![Campus Store report showing the joined Pune total and the value of two unlinked captures](docs/images/city-report.jpg)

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

The solver pins existing links, builds a graph of payments competing for orders and searches each connected group, trying the fewest options first. The server stores the complete set of local matches and constructs global pages on demand. A search with over 20 ambiguous payments or over 256 combinations in one component stops without publishing bounds. Set `ANALYSIS_SECONDS` to a positive number up to 2 in the local .env to shorten the budget. Recreate the API with `make up` and use a new report. A timeout, conflict or infeasible case requires investigation.

See [the run API](docs/04-interfaces.md) and [analysis schema](contracts/analysis.sql). For an existing checkout run `make setup && make demo` after pulling, then `docker compose restart api` if an old API process is still running. Run `make test` for the independent oracle and disposable PostgreSQL tests, and `make browser` for Chrome.

## Play the One Receipt Challenge

1. Open [NeuroDB](http://127.0.0.1:8000/) and choose **Try the challenge**. The default Campus Store report shows ₹10,000 observed in Pune. You can also start from **City total → Challenge** on a report you have already run.
2. Press Tab to reach **P2** and Enter to check it. Both eligible orders, O2 and O3, are in Pune. Knowing which order received ₹1,000 leaves the same ₹11,000–₹11,600 range. Compare the two worlds. P2 stays on O2 and the highlighted P3 link changes city.
3. Choose **Replay**, then **P3**. The demo receipt says O4, so Pune totals ₹11,600 under the matching rules. Choose **What if P3 → O5?** to see the hypothetical ₹11,000 outcome. Either answer settles the city total even while P2 has two possible links.
4. Choose **New blind case** for four shuffled payments. Each side gets one check against the same starting case. **Replay** repeats that case. **Use report case** returns to your pinned data. **Back to report** leaves the analysis without approving a change.

The score measures how much uncertainty a receipt removes even under its least helpful feasible answer. The service compares these guarantees before using any receipt answer. It recommends a payment only when the guarantee is positive. A tie goes to the first payment ID in lexical order. Results are conditional on the matching rules and an accurate receipt.

## Approve and restore a change

The local reviewer uses REVIEWER_TOKEN from the ignored .env file. OPERATOR_TOKEN authorizes QueryMind trials. Keep both private. Enter credentials only in the password field. Reasons and evidence references appear in history.

1. Use **City total → Pune → Review** on the original teaching case. Select P3 and **Approve**, then O4. The proposed join moves from ₹10,000 to ₹10,600. P2 remains unlinked, so the full conditional total of ₹11,600 is still a separate result.
2. Enter a synthetic receipt reference, a reason and the reviewer token. Choose **Approve change** to rerun the report on the new version. Approving P5 instead excludes only the retry. The original capture remains intact. **Defer** leaves a finding open and **Reject** closes that finding. Both leave the head unchanged.
3. Open **Timeline**, compare the original and approved versions and follow the original run link. Choose version 0, enter a restore reason and token, then restore. This creates another version. The previous decisions and runs remain available.
4. For a repeatable rehearsal without changing demo versions run `make review-browser`. It uses an isolated temporary PostgreSQL instance. Run the original challenge on an unmodified teaching dataset. Use `make reset` to add another dataset if needed.

## Benchmark an index

The lab is a separate disposable PostgreSQL container with no published port.

1. Run `make generate` for a 10,000-order synthetic snapshot. Change scale with `make generate ORDERS=50000 SEED=73`. A repeat uses the same dataset ID. The classroom fixture is for functional demonstrations only.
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
- **Rules only** is expected on first launch. For optional model training follow the [reproduction guide](docs/reproduction.md).

## Map of the project

| File | What it answers |
|---|---|
| [AGENTS.md](AGENTS.md) | What every future Codex task should preserve |
| [01 · Product](docs/01-product.md) | Features, screen design, stories, scope and differentiation |
| [02 · System](docs/02-system.md) | Architecture, tables, data flow, isolated benchmarks and write rules |
| [03 · Intelligence](docs/03-intelligence.md) | Detection, matching, uncertainty, question selection and SQL tuning |
| [04 · Interfaces](docs/04-interfaces.md) | API, errors, response shapes, permissions and edge cases |
| [05 · Research](docs/05-research.md) | Data generation, leakage control, ML/DL recipes and comparisons |
| [06 · Delivery](docs/06-milestones.md) | 16-week plan, tasks, demo and completion gates |
| [07 · Quality](docs/07-quality.md) | Acceptance tests, risks, local setup and troubleshooting |
| [08 · Presentation](docs/08-presentation.md) | Demo script, interview notes, sources and next features |
| [09 · Liquid glass](docs/09-ui.md) | Visual reference, interaction requirements and screenshot checks |
| [10 · Dataset integration](docs/10-datasets.md) | S06.5 sources, licenses, sample sizes and split audits |
| [11 · Baselines](docs/11-baselines.md) | Training and validation |
| [12 · GraphSAGE](docs/12-graphsage.md) | Graph construction and selection |
| [13 · Blind evaluation](docs/13-blind-evidence.md) | Matched results, negative findings and exports |
| [14 · Release](docs/14-release.md) | Installation, diagrams, demo, test audit and CV bullets |
| [SQL sketch](contracts/schema.sql) | PostgreSQL schema for migrations |
| [Queries](contracts/queries.sql) | Fixed query catalog with named parameters |
| [OpenAPI](contracts/openapi.json) | HTTP routes and request/response models |
| [Expected result](contracts/golden.json) | Machine-readable default reference result |
| [Experiment log](contracts/experiments.csv) | Empty table for genuine measurements |
