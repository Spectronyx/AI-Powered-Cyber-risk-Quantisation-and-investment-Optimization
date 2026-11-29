<p align="center">
  <img src="assets/banner.svg" alt="RiskOpt — Continuous Cyber Risk Quantification & Budget Optimisation" width="900">
</p>

<h1 align="center">RiskOpt</h1>

<p align="center">
  <a href="https://github.com/Spectronyx/AI-Powered-Cyber-risk-Quantisation-and-investment-Optimization/actions/workflows/ci.yml"><img src="https://github.com/Spectronyx/AI-Powered-Cyber-risk-Quantisation-and-investment-Optimization/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.11-blue.svg" alt="Python 3.11">
  <img src="https://img.shields.io/badge/FastAPI-0.110%2B-009688.svg" alt="FastAPI">
  <img src="https://img.shields.io/badge/tests-105%20passing-brightgreen.svg" alt="Tests">
  <img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License">
  <img src="https://img.shields.io/badge/SIH26105-prototype-7c3aed.svg" alt="SIH26105">
</p>

<p align="center"><em>Quantify cyber risk in rupees. Decide what to fund next.</em></p>

> **Inputs are modelled assumptions. The decision logic is what is being demonstrated.**

---

## The idea

Security budgets are usually argued with severity scores and gut feel. RiskOpt turns that
argument into a **distribution of annual loss in Indian Rupees**, then solves for the set of
security actions that reduces it most under a real budget.

The design combines:

- **FAIR-style Monte Carlo** — annualised loss distributions, not point estimates
- **EPSS / CISA KEV hazard calibration** — vulnerability data becomes event frequency
- **Mixed-Integer Linear Programming (HiGHS)** — exact portfolio selection under constraints
- **Distribution-first reporting** — every money figure carries
  `mean, p10, p50, p90, p95, p99` plus provenance

> **Development history.** An earlier September 2026 iteration was discarded after an emergency.
> This repository contains the rebuilt November 2026 implementation; the Git history reflects it.

---

## What works today

| Capability | Status | Notes |
| :--- | :---: | :--- |
| Sourced priors, PERT/lognormal distributions, seeded RNG | ✅ | `app/core/` — pure Python, no web imports |
| EPSS→hazard, KEV floor, CVSS imputation, INR formatting | ✅ | `₹4.82 Cr`, `₹37.5 L` |
| Synthetic organisation + 8 realistic telemetry fixtures | ✅ | 200 assets, 1,461 findings |
| Typed Pydantic v2 contracts and SQLite/SQLModel storage | ✅ | idempotent upserts |
| Five ingestion adapters with row-level error collection | ✅ | scanner, SIEM, IAM, EDR, CSPM |
| Offline EPSS + KEV enrichment, posture→effectiveness | ✅ | thresholds live in `data/priors.yaml` |
| `POST /api/ingest/{source}` and `GET /health` | ✅ | OpenAPI at `/docs` |
| FAIR quant engine (LEC, VaR, TVaR, CRN, cache) | ✅ | `app/core/quant/` — pure core |
| `GET /api/risk/summary` + snapshot persistence | ✅ | distribution-first response |
| `make demo` — CRN baseline vs. one control | ✅ | range-aware INR output |
| MILP optimiser, baselines, efficient frontier | ✅ | `app/core/optimize/` — pure core + HiGHS |
| Portfolio comparison on shared CRN draws | ✅ | MILP · severity · KEV · ratio · random · brute force |
| Copy-on-write what-if with paired CRN comparisons | ✅ | `app/core/scenarios/` — transformed-input hash |
| NIST · ISO · CIS · CERT-In · DPDP coverage and gaps | ✅ | `app/core/frameworks/` + `data/frameworks/` |
| Audited natural-language queries (LLM never invents money) | ✅ | rules → tools → numeric validation |
| Five Jinja2 + Plotly dashboards with a permanent banner | ✅ | executive · optimizer · scenarios · frameworks · assets |
| Opt-in continuous re-quantification + SSE snapshot stream | ✅ | `app/scheduler.py` + `GET /api/events/risk` |
| Optional official EPSS/KEV refresh (`--dry-run`) | ✅ | writes `data/public`, fixtures untouched |

**Verified build:** `105 passed` · `ruff` clean · `mypy` clean · `make seed` and `make demo` green.

---

## Architecture

```mermaid
flowchart TD
    Scanner[Vulnerability Scanners] --> Ingest[Ingestion Adapters]
    SIEM[SIEM Events] --> Ingest
    IAM[IAM / EDR / CSPM] --> Ingest
    EPSS[EPSS + CISA KEV] --> Enrich[Offline Enrichment]
    Ingest --> Normalise[Canonical Findings & Metrics]
    Enrich --> Normalise
    Normalise --> DB[(SQLite riskopt.db)]
    Priors[(data/priors.yaml)] --> Catalogs[Pure Catalog Loader]
    Catalogs --> Quant[FAIR Monte Carlo]
    Normalise --> Quant
    Quant --> Aggregate[LEC · VaR · TVaR]
    Aggregate --> MILP[HiGHS MILP Optimiser]
    MILP --> Frontier[Budget Frontier]
    Aggregate --> API[FastAPI]
    Frontier --> API
    API --> UI[Jinja2 + Plotly Dashboards]
    API --> NLQ[Audited NLQ Layer]
    WhatIf[Copy-on-write What-if] --> API
    FWK[Framework Coverage] --> API
    API --> SSE[SSE Snapshot Stream]
    Sched[Opt-in Scheduler] --> SSE
    Sched --> API
```

All nodes are implemented. See [`plan.md`](plan.md) and [`tasks.md`](tasks.md) for the exact scope.
New to the codebase? Start with the [`CODEBASE_GUIDE.md`](docs/CODEBASE_GUIDE.md) — a layer-by-layer
decomposition and an eight-pass reading plan.

---

## Quickstart

```bash
# 1. Install (uses uv)
make install

# 2. Verify
make test
make lint

# 3. Load synthetic assets + all five telemetry feeds into riskopt.db
make seed

# 4. Start the API
make run
```

Then:

- Open **<http://localhost:8000/docs>** for the interactive API
- Check **<http://localhost:8000/health>** for seed and trial settings
- Open **<http://localhost:8000/dashboards/executive>** for the executive dashboard
  (also `/dashboards/optimizer`, `/scenarios`, `/frameworks`, `/assets`)
- Ingest a fixture:

```bash
curl -F "file=@data/fixtures/sample_scanner.csv" \
  http://localhost:8000/api/ingest/scanner
```

### Seeded dataset

| Record | Count |
| :--- | ---: |
| Assets | 200 |
| Threat scenarios | 6 |
| Remediation actions | 7 |
| Normalised findings | 1,461 |
| Posture metrics | 17 |
| Telemetry observations | 6 |

---

## API surface

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Status, seed, Monte Carlo trial count |
| `POST` | `/api/ingest/scanner` | Vulnerability CSV → canonical findings |
| `POST` | `/api/ingest/siem` | Event JSON → telemetry observations |
| `POST` | `/api/ingest/iam` | IAM JSON → posture metrics |
| `POST` | `/api/ingest/edr` | EDR JSON → posture metrics |
| `POST` | `/api/ingest/cspm` | CSPM JSON → posture metrics |
| `GET` | `/api/risk/summary` | FAIR ALE distributions, LEC, by-unit/by-asset roll-ups |
| `GET` | `/api/optimize/actions` | Selectable controls with cost distributions and effects |
| `GET` | `/api/optimize/recommendation` | HiGHS MILP allocation for a budget and effort limit |
| `GET` | `/api/optimize/frontier` | Budget sweep with knee detection |
| `GET` | `/api/optimize/compare` | All strategies evaluated on identical CRN draws |
| `POST` | `/api/optimize/evaluate` | Distribution-only evaluation of an explicit portfolio |
| `GET` | `/api/assets` | Canonical asset inventory and business units |
| `GET` | `/api/scenarios/catalog` | Threat scenarios used by the quantifier |
| `POST` | `/api/scenarios/what-if` | Paired baseline/edited distributions after input edits |
| `GET` | `/api/frameworks/maps` | Validated NIST · ISO · CIS · CERT-In · DPDP maps |
| `GET` | `/api/frameworks/coverage` | Covered/partial/gap controls for a selected portfolio |
| `POST` | `/api/nlq/query` | Audited answer with deterministic tool calls and quotes |
| `GET` | `/api/events/risk` | SSE stream of distribution-bearing snapshot updates |

Rejected rows never abort a batch — each response includes a `errors[]` list with row index
and reason. Ingest responses also carry `input_provenance: "ingested"` and an
`assumption_warning`. Every monetary response carries provenance and the mandatory warning; the
NLQ response additionally records each tool call and verifies that all numeric tokens were quoted
from deterministic output.

Continuous re-quantification is **off by default**. Enable it with `ENABLE_SCHEDULER=true` and set
`REQUANT_INTERVAL_MIN`; each completed run is upserted as a snapshot and broadcast over
`/api/events/risk`. Refresh live public feeds without touching shipped fixtures via
`.venv/bin/python scripts/fetch_public_data.py --dry-run` (drop `--dry-run` to download).

---

## Design rules we do not break

1. **No single-point rupee figures.** Money is always a `DistributionSummary`:
   `mean, p10, p50, p90, p95, p99`.
2. **Every number has a source.** Priors and posture targets live in `data/priors.yaml` with
   `source`, `confidence` (`low|med|high`) and `min/mode/max`.
3. **Determinism.** One seeded `numpy.random.Generator` factory, with Common Random Numbers
   for before/after comparisons.
4. **Pure cores.** Quantification and optimisation modules never import FastAPI or the database.
5. **Honest inputs.** Every monetary response includes provenance and an assumption warning.

---

## Repository map

```text
app/
  core/          pure statistics, catalogs, quant + optimiser cores
    scenarios/     copy-on-write what-if transformations
    frameworks/    deterministic control-coverage mapper
  schemas/       Pydantic v2 domain + API contracts
  models/        SQLModel tables
  ingest/        adapters, normalisation, enrichment, persistence
  api/           all routers + shared analysis/service helpers
  nlq/           rules parser, deterministic tools, audited agent
  web/           Jinja2 templates + Plotly/vanilla-JS assets
  scheduler.py   opt-in continuous re-quantification
data/
  priors.yaml        all numeric assumptions with provenance
  threat_scenarios.yaml · controls_catalog.yaml
  frameworks/        NIST · ISO · CIS · CERT-In · DPDP mappings
  fixtures/          offline EPSS, KEV and tool exports
  public/            optional live EPSS/KEV refresh (not committed)
context/           compact encoded session state + dictionary
docs/decisions.md   architectural decision records (ADR-001…009)
docs/CODEBASE_GUIDE.md  decomposition + eight-pass reading plan
scripts/seed_db.py  idempotent database seeding
scripts/demo.py     CRN baseline vs. one control
scripts/fetch_public_data.py  optional public feed refresh
tests/              core · ingest · api · e2e
```

---

## Roadmap

```text
Sprint 0-4  ████████████████████████████   100%  foundation · data · ingestion · quant engine
Sprint 5    ████████████████████████████   100%  MILP optimiser · baselines · frontier · API
Sprint 6    ████████████████████████████   100%  what-if · frameworks · NLQ · dashboards · SSE
Status      feature-complete against AGENTS.md; 105 tests green
```

---

## Limitations

- Enterprise connectors are not implemented; adapters read documented CSV/JSON exports.
- Loss magnitudes are sourced priors with wide ranges, not measured Indian loss data.
- Outputs are decision-support estimates; the optimiser is exact **given** the modelled inputs.
- Controls combine multiplicatively; only mass-exploitation correlation is modelled explicitly.
- The NLQ layer quotes deterministic tool output; it cannot interpret or verify the quality of the
  underlying assumptions, and the optional LLM paraphrase is discarded if it invents a number.
- Framework mappings are indicative control-to-action links, not a legal compliance attestation.
- Continuous re-quantification is opt-in; dashboards are a live view of modelled snapshots, not a
  production SIEM. The prototype is feature-complete but still a demonstration, not a certified tool.

---

## Cite this project

`CITATION.cff` is included, so GitHub offers a **Cite this repository** button.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for setup, ground rules and the sprint workflow.

## License

Released under the [MIT License](LICENSE).
