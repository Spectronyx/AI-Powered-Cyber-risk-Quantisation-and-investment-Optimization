# Continuous Cyber Risk Quantification and Budget Optimisation (SIH26105)

A production-quality quantitative cyber risk platform built in **Python 3.11 + FastAPI**. Combines Open FAIR-style Monte Carlo loss simulation, EPSS/KEV empirical hazard modeling, and Mixed-Integer Linear Programming (MILP) using HiGHS (`scipy.optimize.milp`) to find mathematically optimal cyber security investment allocations under strict budgetary and operational constraints.

---

## Current implementation status (2026-11-29)

> **Development history:** An initial iteration of this project was started in September 2026
> but had to be discarded following an emergency. The present codebase is the rebuilt version,
> written during November 2026. The Git history below reflects that current implementation.

The capabilities below describe the **target** system. What is actually built today:

- **Done:** Sprint 0–3 — config/health, priors/distributions/RNG/hazard/money, synthetic org
  generator and fixtures, typed Pydantic schemas, SQLModel tables + `app/db.py`, pure catalog
  loader, five ingestion adapters with EPSS/KEV enrichment, posture-based effectiveness mapping,
  idempotent `make seed`, and `POST /api/ingest/{source}`.
- **Verified:** 42 tests passing; `ruff` and `mypy` clean; seeding loads 200 assets, 6 scenarios,
  7 actions, 1461 findings, 17 posture metrics and 6 telemetry observations with zero row errors.
- **Not built yet:** FAIR Monte Carlo quant engine, MILP optimizer, what-if/framework APIs,
  NLQ layer, dashboards and scheduler. See `plan.md` and `tasks.md` for the active sprint.

---

## Key Capabilities

1. **Deterministic FAIR-Style Monte Carlo Risk Quantification:**
   - Loss Exceedance Curves (LEC), VaR, TVaR (Conditional VaR), and Annualized Loss Expectancy (ALE) distributions.
   - Vectorized Monte Carlo over 10,000+ trials in seconds using Common Random Numbers (CRN).
   - Zero single-point rupee estimates: all monetary figures reported as full distribution summaries (`mean, p10, p50, p90, p95, p99`) in Indian Rupees (INR) with crore/lakh rendering (`₹Cr`, `₹L`).

2. **Exact MILP Budget Optimization (HiGHS):**
   - Solves the non-additive portfolio selection problem where actions share overlap and non-linear multiplicative mitigations.
   - Evaluates optimal portfolios against benchmark baselines: Severity-First (CVSS), KEV-First (CISA Known Exploited Vulnerabilities), Greedy Marginal ROI, and Feasible Random Portfolios.
   - Efficient frontier generation with automated knee detection (Kneedle / maximum chord distance).

3. **Multi-Source Ingestion & Enrichment:**
   - Documented CSV/JSON adapters for Vulnerability Scanners, SIEM event feeds, IAM, EDR, and CSPM posture metrics.
   - Offline & online EPSS (FIRST.org) and CISA KEV data enrichment.
   - Bayesian Gamma-Poisson calibration from observed security telemetry to scale Threat Event Frequencies (TEF).

4. **Continuous Operation & Real-Time Monitoring:**
   - Incremental re-quantification triggered on ingest or data shift using scenario sample vector caching.
   - Server-Sent Events (SSE) live risk stream.
   - Interactive Jinja2 + Plotly.js executive, optimizer, what-if scenario simulation, compliance framework, and asset drill-down dashboards.

5. **Compliance Framework Gap Ranking:**
   - Pre-mapped coverage against NIST CSF 2.0, ISO/IEC 27001:2022 Annex A, CIS Controls v8, CERT-In Directions (April 2022), and DPDP Act 2023 security safeguards.
   - Prioritizes compliance gaps by their quantified cyber risk reduction in INR.

---

## Architecture Overview

```mermaid
flowchart TD
    subgraph Ingestion & Enrichment
        Scanner[Vulnerability Scanners] --> Ingest[Adapters & Normalization]
        SIEM[SIEM Event Feeds] --> Ingest
        Posture[IAM / EDR / CSPM] --> Ingest
        EPSS_KEV[EPSS & CISA KEV Data] --> Ingest
    end

    subgraph Core Engines [app/core/ - Pure Logic]
        Ingest --> Hazard[EPSS-Hazard Calibration]
        Ingest --> PostureCal[Control Effectiveness]
        Hazard --> QuantEngine[FAIR Monte Carlo Engine]
        PostureCal --> QuantEngine
        Priors[(data/priors.yaml)] --> QuantEngine
        QuantEngine --> Aggregate[Loss Exceedance & VaR Rollups]
        Aggregate --> MILP[Exact MILP Optimizer HiGHS]
        MILP --> Frontier[Budget Frontier & Knee Detection]
        QuantEngine --> WhatIf[What-If Scenario Simulation]
    end

    subgraph Service & UI
        QuantEngine --> DB[(SQLite riskopt.db)]
        Scheduler[Continuous APScheduler] --> QuantEngine
        Aggregate --> API[FastAPI Endpoints]
        MILP --> API
        API --> Dashboard[Executive & Optimizer Dashboards Plotly.js]
        API --> NLQ[Audited Natural-Language Query Layer]
    end
```

---

## Quickstart

```bash
# 1. Install dependencies into virtualenv
make install

# 2. Run test suite
make test

# 3. Seed synthetic organization data
make seed

# 4. Start the server
make run
# Dashboard: http://localhost:8000/dashboard
# OpenAPI Docs: http://localhost:8000/docs

# 5. Run headline demonstration
make demo
```

---

## Assumptions and Data Provenance

The system is demonstrated on synthetic and public data:
- **Input Provenance:** Every monetary API response explicitly tags `"input_provenance": "synthetic|public_prior|ingested"` and provides an `assumption_warning`.
- **Anchors:** All loss component priors and frequency distributions reside in `data/priors.yaml` with explicit source references, confidence levels (`low|med|high`), and PERT parameters (`min, mode, max`). Anchor references cite the IBM Cost of a Data Breach India benchmark and DPDP Act 2023 statutory penalty limits.

---

## Limitations

- Enterprise connectors are not implemented; adapters read documented CSV/JSON exports.
- Loss magnitudes are priors with wide ranges, not measured Indian loss data.
- Outputs are decision-support estimates; the optimisation result is exact **given** the modelled inputs.
- Independence assumptions: controls combine multiplicatively; a shared systemic factor models only mass-exploitation correlation.
