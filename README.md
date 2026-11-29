<p align="center">
  <img src="assets/banner.svg" alt="RiskOpt — Continuous Cyber Risk Quantification & Budget Optimisation" width="900">
</p>

<h1 align="center">RiskOpt</h1>

<p align="center">
  <a href="https://github.com/Spectronyx/AI-Powered-Cyber-risk-Quantisation-and-investment-Optimization/actions/workflows/ci.yml"><img src="https://github.com/Spectronyx/AI-Powered-Cyber-risk-Quantisation-and-investment-Optimization/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.11-blue.svg" alt="Python 3.11">
  <img src="https://img.shields.io/badge/FastAPI-0.110%2B-009688.svg" alt="FastAPI">
  <img src="https://img.shields.io/badge/tests-42%20passing-brightgreen.svg" alt="Tests">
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
| FAIR quant engine (LEC, VaR, TVaR, CRN, cache) | 🚧 | Sprint 4 |
| MILP optimiser, baselines, efficient frontier | 🚧 | Sprint 5 |
| What-if, framework gaps, NLQ, Plotly dashboards | 🚧 | Sprint 6 |

**Verified build:** `42 passed` · `ruff` clean · `mypy` clean · `make seed` green with 0 row errors.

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

    classDef future fill:#eef3f8,stroke:#8fa6bd,stroke-dasharray:5 4,color:#5d7186;
    class Quant,Aggregate,MILP,Frontier,UI,NLQ future;
```

Solid nodes are implemented today; dashed nodes are the next sprints. See
[`plan.md`](plan.md) and [`tasks.md`](tasks.md) for the exact scope.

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

Rejected rows never abort a batch — each response includes a `errors[]` list with row index
and reason. Ingest responses also carry `input_provenance: "ingested"` and an
`assumption_warning`.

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
  schemas/       Pydantic v2 domain contracts
  models/        SQLModel tables
  ingest/        adapters, normalisation, enrichment, persistence
  api/           health + ingestion routers
  synthetic/     reproducible organisation generator
data/
  priors.yaml        all numeric assumptions with provenance
  threat_scenarios.yaml · controls_catalog.yaml
  frameworks/        NIST · ISO · CIS · CERT-In · DPDP mappings
  fixtures/          offline EPSS, KEV and tool exports
context/           compact encoded session state + dictionary
docs/decisions.md   architectural decision records
scripts/seed_db.py  idempotent database seeding
tests/              core · ingest · api · e2e
```

---

## Roadmap

```text
Sprint 0-3  ████████████████████░░░░░░░░   50%   foundation · data · contracts · ingestion
Sprint 4    ░░░░░░░░░░░░░░░░░░░░░░░░░░░    FAIR quant engine + risk API
Sprint 5    ░░░░░░░░░░░░░░░░░░░░░░░░░░░    MILP optimiser + frontier
Sprint 6    ░░░░░░░░░░░░░░░░░░░░░░░░░░░    What-if · frameworks · NLQ · dashboards
```

---

## Limitations

- Enterprise connectors are not implemented; adapters read documented CSV/JSON exports.
- Loss magnitudes are sourced priors with wide ranges, not measured Indian loss data.
- Outputs are decision-support estimates; the optimiser is exact **given** the modelled inputs.
- Controls combine multiplicatively; only mass-exploitation correlation is modelled explicitly.
- The quant engine, optimiser and dashboards are still under active development.

---

## Cite this project

`CITATION.cff` is included, so GitHub offers a **Cite this repository** button.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for setup, ground rules and the sprint workflow.

## License

Released under the [MIT License](LICENSE).
