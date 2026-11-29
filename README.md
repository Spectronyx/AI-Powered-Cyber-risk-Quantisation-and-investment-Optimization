<p align="center">
  <img src="assets/banner.svg" alt="RiskOpt — Continuous Cyber Risk Quantification & Budget Optimisation" width="900">
</p>

# RiskOpt

<a href="https://github.com/Spectronyx/AI-Powered-Cyber-risk-Quantisation-and-investment-Optimization/actions/workflows/ci.yml"><img src="https://github.com/Spectronyx/AI-Powered-Cyber-risk-Quantisation-and-investment-Optimization/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
<img src="https://img.shields.io/badge/python-3.11-blue.svg" alt="Python 3.11">
<img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License">

Continuous cyber risk quantification and budget optimisation. Python 3.11, FastAPI, SQLite, NumPy and SciPy. Built for SIH26105.

> Inputs are modelled assumptions. The decision logic is what is being demonstrated.

## What it does

Security budgets are usually argued with severity scores. RiskOpt estimates annual loss in rupees as a range, then works out which controls to fund under a budget.

The loss model follows FAIR. Threat event frequency comes from EPSS and CISA KEV data, loss magnitudes come from sourced PERT priors, and a seeded Monte Carlo simulation produces mean, p10, p50, p90, p95 and p99 for every rupee figure. A HiGHS mixed-integer optimiser selects controls under budget, effort, dependency and exclusion constraints. Before and after comparisons use common random numbers, so the difference is paired rather than two independent runs.

An earlier September 2026 iteration was discarded after an emergency. This repository is the rebuilt November 2026 version.

## Running it locally

```bash
make install     # uv pip install -e ".[dev]"
make test
make lint        # ruff and mypy
make seed        # load synthetic assets and five telemetry feeds into riskopt.db
make run         # uvicorn on port 8000
```

Then open <http://localhost:8000/docs> for the API, <http://localhost:8000/health> for the current seed and trial count, or <http://localhost:8000/dashboards/executive> for the dashboard. Other dashboards are at `/dashboards/optimizer`, `/scenarios`, `/frameworks` and `/assets`.

To try ingestion:

```bash
curl -F "file=@data/fixtures/sample_scanner.csv" \
  http://localhost:8000/api/ingest/scanner
```

The seeded database has 200 assets, 6 threat scenarios, 7 remediation actions, 1,461 findings, 17 posture metrics and 6 telemetry observations.

## How the code fits together

```text
fixtures / adapters  ->  canonical records  ->  SQLite
                                  |
                                  v
                     FAIR Monte Carlo engine
                                  |
                  +---------------+---------------+
                  v                               v
          HiGHS MILP optimiser          what-if / framework mapper
          (what to fund)                (what changes if edited)
                  +---------------+---------------+
                                  v
                  API  ->  dashboards / NLQ / SSE / scheduler
```

The two engines are in `app/core/quant/` and `app/core/optimize/`. They take plain Pydantic inputs and return plain Pydantic outputs; they do not import FastAPI or SQLModel. `app/api/` converts HTTP requests and database rows into those inputs. `app/nlq/` and `app/web/` are clients of the same API and core functions.

`docs/CODEBASE_GUIDE.md` has a layer-by-layer breakdown and a reading order. `plan.md` and `tasks.md` record the sprint scope.

## API

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Status, seed, Monte Carlo trial count |
| `POST` | `/api/ingest/scanner` | Vulnerability CSV to canonical findings |
| `POST` | `/api/ingest/siem` | Event JSON to telemetry observations |
| `POST` | `/api/ingest/iam` | IAM JSON to posture metrics |
| `POST` | `/api/ingest/edr` | EDR JSON to posture metrics |
| `POST` | `/api/ingest/cspm` | CSPM JSON to posture metrics |
| `GET` | `/api/risk/summary` | Annual loss distributions, LEC, by-unit and by-asset roll-ups |
| `GET` | `/api/optimize/actions` | Selectable controls with cost distributions and effects |
| `GET` | `/api/optimize/recommendation` | HiGHS allocation for a budget and effort limit |
| `GET` | `/api/optimize/frontier` | Budget sweep with knee detection |
| `GET` | `/api/optimize/compare` | Strategies evaluated on identical CRN draws |
| `POST` | `/api/optimize/evaluate` | Distribution-only evaluation of an explicit portfolio |
| `GET` | `/api/assets` | Asset inventory and business units |
| `GET` | `/api/scenarios/catalog` | Threat scenarios used by the quantifier |
| `POST` | `/api/scenarios/what-if` | Paired baseline and edited distributions after input edits |
| `GET` | `/api/frameworks/maps` | NIST, ISO, CIS, CERT-In and DPDP maps |
| `GET` | `/api/frameworks/coverage` | Covered, partial and gap controls for a portfolio |
| `POST` | `/api/nlq/query` | Answer with tool calls and quoted tool output |
| `GET` | `/api/events/risk` | SSE stream of snapshot updates |

Ingestion never aborts a whole batch over one bad row. Each response has an `errors[]` list with the row index and reason, plus `input_provenance` and `assumption_warning`. Every monetary response carries the same provenance and warning. The NLQ response records its tool calls and checks that every number in the answer was quoted from tool output.

Continuous re-quantification is off by default. Set `ENABLE_SCHEDULER=true` and `REQUANT_INTERVAL_MIN` to turn it on. Each run is upserted as a snapshot and broadcast on `/api/events/risk`. To refresh public feeds without touching the shipped fixtures, run `.venv/bin/python scripts/fetch_public_data.py --dry-run`. Drop `--dry-run` to download.

## Rules the code follows

1. Money is always a `DistributionSummary` with `mean`, `p10`, `p50`, `p90`, `p95` and `p99`. No bare rupee scalar leaves an engine.
2. Numeric assumptions live in `data/priors.yaml` with `source`, `confidence` and `min/mode/max`. Nothing important is hard-coded in Python.
3. One seeded `numpy.random.Generator` factory. Comparisons use common random numbers.
4. The quant and optimisation cores have no FastAPI or database imports.
5. Every monetary response includes provenance and an assumption warning.

## Layout

```text
app/
  core/          pure statistics, catalogs, quant and optimisation cores
    scenarios/   copy-on-write what-if transformations
    frameworks/  control-coverage mapper
  schemas/       Pydantic v2 domain and API contracts
  models/        SQLModel tables
  ingest/        adapters, normalisation, enrichment, persistence
  api/           routers and shared analysis/service helpers
  nlq/           rules parser, deterministic tools, audited agent
  web/           Jinja2 templates, Plotly and vanilla JS
  scheduler.py   opt-in continuous re-quantification
data/
  priors.yaml, threat_scenarios.yaml, controls_catalog.yaml
  frameworks/    control maps
  fixtures/      offline EPSS, KEV and tool exports
  public/        optional feed refresh, not committed
context/         encoded session state and its dictionary
docs/            decision records and CODEBASE_GUIDE.md
scripts/         seed_db.py, demo.py, fetch_public_data.py
tests/           core, ingest, api and e2e
```

## Tests

`make test` runs 105 tests. `make lint` runs `ruff check .` and `mypy app scripts`. Both are clean at the time of writing. `make demo` prints a paired FAIR comparison for one control.

## Limitations

- No enterprise connectors. Adapters read documented CSV and JSON exports.
- Loss magnitudes are sourced priors with wide ranges, not measured Indian loss data.
- The optimiser is exact given the modelled inputs. That is not the same as a measured return on security spend.
- Control effects combine multiplicatively. Only mass-exploitation correlation is modelled explicitly.
- The NLQ layer quotes deterministic tool output. It cannot judge whether the underlying assumptions are good, and an LLM paraphrase is discarded if it invents a number.
- Framework maps are indicative control-to-action links, not a compliance attestation.
- This is a decision-support prototype, not a production SIEM or a certified tool.

## Cite this project

`CITATION.cff` is included, so GitHub offers a Cite this repository button.

## Contributing

See `CONTRIBUTING.md` for setup and ground rules.

## License

Released under the MIT License.
