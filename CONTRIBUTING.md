# Contributing to NeuroDB

For a small fix, reproduce the issue with the synthetic Campus Store case, add a failing test, then make the smallest change that resolves it. Use a branch and include the behavior before and after the fix in the pull request.

## Local checks

Run `python3 -m unittest discover -s tests -v` from the repository root for the portable suite. See [setup](QUICKSTART.md) for the full environment.

| If you change | Also check |
|---|---|
| Reports, API or database | `make test` with Docker running. Keep [OpenAPI](contracts/openapi.json), migrations and the tests in sync. |
| Dashboard | `make web`, `make demo`, then `make browser` with Chrome installed. Exercise keyboard navigation at 1440×900, 768×1024 and 390×844. |
| Review transactions | `make review-browser` with loopback port 8015 free. |
| QueryMind | On an isolated lab, run `make generate`, `make benchmark` and `make lab-browser` after starting the demo. Check full row equality and write cost. |
| Research | Use the [reproduction guide](docs/reproduction.md) and document source, split, seed and limitations. Use `make evidence` for a completed run. |

Keep the [independent example](starter/demo.py) separate from application logic. Preserve immutable snapshots, version-pinned reports, integer money and explicit uncertainty. Models can rank options. Only an authorized reviewer can approve a change.

## Before sharing

- Review `git diff --cached` and `git status --short`. Keep credentials, database files, downloaded data, identifiers, trained models and private answers local.
- Use synthetic examples in screenshots and bug reports. For a sensitive issue, contact the repository owner privately. Omit credentials and personal data.
- Record the checks you actually ran. Describe skipped checks and missing dependencies. Include measured regressions as well as gains.
- Keep comparisons on the published test cohort fixed. A different model selection requires a new independent cohort.

The [quality matrix](docs/07-quality.md) defines acceptance checks. [STATUS.md](STATUS.md) records the milestones and local verification history.
