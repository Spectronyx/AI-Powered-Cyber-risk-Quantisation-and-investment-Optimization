# Architectural Decisions & Assumptions Log

## Decision Records

### ADR-001: Project Layout and Module Organization
- **Date**: 2026-11-02
- **Context**: Need a production-quality, type-safe Python 3.11 + FastAPI prototype for Cyber Risk Quantification and Budget Optimization (SIH26105).
- **Decision**:
  - Root directory contains `pyproject.toml`, `Makefile`, `.env.example`, `README.md`, `AGENTS.md`.
  - Pure computation modules located in `app/core/` have **zero** dependencies on FastAPI or SQLModel/SQLite.
  - All stochastic samplers use seeded numpy Generator instances with support for common random numbers (CRN) by accepting uniform random inputs `u`.
  - Database persistence uses SQLModel (`riskopt.db`).
  - Web UI uses server-rendered Jinja2 templates with Plotly.js CDN and vanilla JS, requiring no Node build step.
  - Package is installed in editable mode (`pip install -e .`).

### ADR-002: Determinism and Random Number Generation
- **Context**: Requirement 4 states all randomness must pass through a single seeded `numpy.random.Generator` factory.
- **Decision**:
  - `app/core/rng.py` implements a central generator factory `get_rng(seed)`.
  - Common Random Numbers (CRN) are preserved across before/after intervention simulations by generating and storing uniform vectors `u ~ U(0,1)` for Poisson count inversion (`poisson.ppf`) and parameter variations.
  - Per-scenario instance seeds are derived deterministically using `hash((seed, scenario_instance_id))` to ensure spatial isolation (adding an asset does not perturb other assets' Monte Carlo draws).

### ADR-003: Monetary Output Representation and Integrity
- **Context**: Rule 3 mandates never presenting a single-point rupee figure; every monetary output is a distribution summary: `mean, p10, p50, p90, p95, p99`.
- **Decision**:
  - `DistributionSummary` pydantic model in `app/schemas/` enforces these 6 distribution metrics.
  - `format_inr()` formats currency using Indian numbering system (Lakhs: `₹L`, Crores: `₹Cr`).
  - Every API response containing monetary outputs includes `input_provenance` ("synthetic" | "public_prior" | "ingested") and `assumption_warning`.

### ADR-004: Empirical Hazard Calibration & Prior Distribution Anchors
- **Context**: Cyber risk quantification requires translating vulnerability exploit metrics (EPSS) and known exploitation (KEV) into additive hazard intensities for Poisson event processes.
- **Decision**:
  - `annualise_epss(p30) = 1 - (1 - p30)**(365/30)`.
  - Monotonic hazard rate $\text{hazard}(p) = -\ln(1 - p)$ is calibrated with odds-based network exposure modifiers and a CISA KEV floor of 0.25.
  - Beta-PERT parameterization $a, m, b, \lambda=4$ accepts uniform random vectors $u$ for Common Random Numbers.
  - Analytical moments and Lognormal CI solutions ensure zero runtime approximation overhead.
  - Anchors in `data/priors.yaml` explicitly cite the IBM Cost of a Data Breach Report 2024 (India benchmark: ₹19.5 Cr average breach cost) and statutory penalty caps under the Digital Personal Data Protection (DPDP) Act 2023 Schedule (up to ₹250 Cr for reasonable safeguard failures).

### ADR-005: Synthetic Organization & Telemetry Generation Schema
- **Context**: Phase 2 requires realistic synthetic enterprise organization generation with true-to-life asset distributions, skewed EPSS vulnerabilities, KEV flags, posture metrics, and SIEM event streams.
- **Decision**:
  - Asset criticality distribution follows an authentic tier pyramid: crown jewels (level 5) are restricted to 6%, with levels 1-3 constituting >70%.
  - Offline EPSS sample follows a heavy log-normal skew ($\mu=-6.0, \sigma=1.6$) mimicking FIRST EPSS v3 empirical distributions (median < 0.01).
  - CISA KEV membership is assigned to ~1.6% of vulnerabilities with elevated exploit probabilities.
  - Telemetry fixtures are serialized directly to `data/fixtures/` matching real scanner CSV (Qualys/Nessus style) and JSON schema formats for seamless ingestion adapter validation.

### ADR-006: Sprint 3 Contracts, Persistence and Ingestion Boundaries
- **Date**: 2026-11-29
- **Context**: The statistical foundation (Phases 0–2) had no typed domain contracts, no persistence, and no way to read the generated fixtures back into the system. Sprint 3 made data usable by the future quant engine without leaking web/DB concerns into pure logic.
- **Decision**:
  - Every domain boundary is a Pydantic v2 model in `app/schemas/`; `DistributionSummary` is the only legal money representation and `ProvenanceMixin` enforces `input_provenance` + `assumption_warning` on money-bearing responses.
  - `app/core/catalogs.py` is pure: it validates `priors.yaml`, `threat_scenarios.yaml` and `controls_catalog.yaml` into typed models and hashes raw bytes for a deterministic `input_hash`. No FastAPI/SQLModel imports.
  - SQLModel tables store catalogue payloads as JSON strings and keep scalar columns indexed; upsert helpers make seeding idempotent.
  - Missing confidence metadata on scenario TEFs was added explicitly to `data/threat_scenarios.yaml` rather than defaulted in Python, preserving rule 2.
  - Posture-to-effectiveness targets live in `data/priors.yaml:posture_effectiveness`; the weakest relevant observed factor scales each modelled control effect, bounded to [0,1].
  - Adapters never raise on a bad row: each returns `IngestionResult` with typed `RowError` entries; `POST /api/ingest/{source}` uploads are upserted idempotently.
- **Consequences**: 42 tests green, `make lint` clean, `make seed` loads 200 assets / 6 scenarios / 7 actions / 1461 findings / 17 posture metrics / 6 telemetry observations with zero row errors. Sprint 4 can consume typed findings and catalogs directly.
