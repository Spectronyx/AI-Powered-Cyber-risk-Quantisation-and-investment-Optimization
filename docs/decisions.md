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
  - Web UI uses server-rendered Jinja2 templates with vanilla JS and local SVG chart helpers,
    requiring no Node build step and no external chart bundle.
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

### ADR-007: Sprint 4 FAIR Quantification Core and Distribution-First Risk API
- **Date**: 2026-11-29
- **Context**: The paper specifies `EAL = LEF × LM` with low/most-likely/high ranges, but the
  repository had no engine to convert typed findings and sourced priors into annual loss
  distributions. Sprint 4 had to deliver that engine without coupling it to FastAPI or SQLite.
- **Decision**:
  - `app/core/quant/` is pure: `loss_model` samples IR, recovery, per-record legal,
    lognormal reputation and Bernoulli regulatory components, applies the statutory cap and
    then the per-event cap; `scenario_sim` converts EPSS/KEV/exposure into a hazard pressure
    and samples Poisson event counts from PERT TEFs; `aggregate` produces distribution
    summaries, LEC, VaR/TVaR and roll-ups; `engine` orchestrates all scenarios.
  - Common Random Numbers are structural: one `SimulationDraws` bundle is generated from
    derived seeds and reused for baseline and mitigated runs, so ΔEAL is not contaminated by
    different random draws.
  - The internet-facing uplift that was previously hardcoded in `hazard.py` is now a sourced
    PERT in `data/priors.yaml` (`hazard_model.asset_internet_facing_uplift`); the legacy
    default remains only when no configuration is passed.
  - Company-level loss is simulated per scenario; business-unit and per-asset distributions
    are deterministic exposure-weighted allocations that conserve the organisation total on
    every trial. This is documented as an allocation, not an independent asset simulation.
  - `GET /api/risk/summary` returns `RiskSnapshotResponse` (all money as
    `DistributionSummary`) plus `input_provenance` and `assumption_warning`; snapshots are
    upserted by deterministic id so repeat runs are idempotent.
- **Consequences**: 62 tests green, `ruff`/`mypy` clean, `make demo` prints range-aware
  before/after ALE with CRN. Sprint 5 can reuse `by_scenario` trial arrays for ΔEAL in the
  MILP optimiser.

### ADR-008: Sprint 5 Portfolio Optimisation with Penalised Overlap
- **Date**: 2026-11-29
- **Context**: The paper specifies `Maximize Σⱼ ΔEALⱼ xⱼ − λ·U(x)` under a budget constraint,
  but catalog controls overlap (EDR and immutable backup both reduce ransomware loss) and the
  repository had no optimiser, baselines or frontier. The optimiser must stay pure and may not
  emit single-point rupee figures.
- **Decision**:
  - `app/core/optimize/` is pure. `action_model` reduces each catalog effect to
    `effectiveness.mode × posture_modifier × criticality-weighted asset share`; declared
    finding removals are passed to the quantifier as an updated finding set.
  - Portfolio effects combine multiplicatively as retained loss factors in the Monte Carlo
    engine. Common Random Numbers are shared by baseline and every candidate portfolio, so the
    reported ΔEAL distribution is a paired comparison rather than two independent simulations.
  - The MILP uses the paper's linear benefit surrogate minus `λ × U(x)`, where `U(x)` is the
    sum of pairwise shared-benefit products. The penalty `λ` is a sourced PERT mode in
    `data/priors.yaml` (`optimization.overlap_penalty_lambda`); overlap variables are continuous
    and become exact for binary parent selections. Budget, effort, dependency and exclusion
    constraints are hard constraints. This is deliberately a conservative surrogate, not a
    claim that control benefits are empirically additive.
  - Baselines (severity-first, KEV-first, greedy benefit/cost, seeded random), a budget sweep with
    geometric knee detection, and exhaustive enumeration for at most 20 actions are evaluated
    through the same CRN engine. Brute force validates the MILP surrogate, not the Monte Carlo
    ordering.
  - `/api/optimize/{actions,recommendation,frontier,compare,evaluate}` return cost, avoided-loss,
    net-benefit and residual-ALE distributions only, plus `input_provenance` and
    `assumption_warning`. No solver objective scalar is exposed as money.
- **Consequences**: 80 tests green, `ruff`/`mypy` clean, seed/demo green. The MILP optimum matches
  exhaustive search on the shipped seven-action catalog; a ₹1 Cr budget selects MFA plus managed
  EDR in the synthetic demonstration. The optimiser ranks modelled decisions; it does not assert
  measured return on security investment. Sprint 6 can build what-if, framework, NLQ and UI layers
  on these distribution-bearing endpoints.

### ADR-009: Copy-on-write what-if, audited NLQ and honest live dashboards
- **Date**: 2026-11-29
- **Context**: Sprint 6 needed interactive what-if analysis, framework coverage, a natural-language
  question layer, dashboards and continuous re-quantification. The central risks were accidental
  mutation of persisted inputs, stale Monte Carlo samples being reused after an input edit, an LLM
  inventing rupee figures, and dashboards showing single-point money.
- **Decision**:
  - `app/core/scenarios/whatif.py` is pure and applies every edit to detached Pydantic copies.
    The transformed state carries a canonical-JSON digest that includes the edited catalog, assets
    and findings; this digest becomes the catalog `input_hash`, so the scenario sample cache key
    changes and edited runs can never reuse baseline draws.
  - `app/core/frameworks/mapper.py` is pure and validates every `data/frameworks/*.json` map against
    the remediation catalog. A control is `covered` only when all mapped actions are selected,
    `partial` when some are and `gap` when none are; coverage output is count/ID based and carries
    no monetary values.
  - The NLQ layer is rules-first. `rules.py` extracts only explicitly stated intents and parameters;
    `tools.py` calls the same engines as the HTTP APIs and returns exact `quotes`; `agent.py`
    validates every numeric token of the answer against those quotes. The optional Anthropic call
    may only paraphrase quotes and is discarded if it introduces an unquoted number. All invocations
    are recorded as `tool_calls`/`tool_results` in the response.
  - `app/web/` dashboards are server-rendered Jinja2 with vanilla JS and local SVG charts; every
    rupee value is rendered as a `mean/p10/p50/p90/p95/p99` card. Browser pages use
    `UI_N_TRIALS` (default 1000) so they load quickly; API clients and the demo keep `N_TRIALS`.
  - `app/scheduler.py` runs one-shot or interval re-quantification but is disabled unless
    `ENABLE_SCHEDULER=true`; `app/api/events.py` fans snapshots out over SSE via a loop-bound
    `EventHub`. Snapshot writes go through the shared `upsert_snapshot` helper for idempotency.
  - `scripts/fetch_public_data.py` writes refreshed EPSS/KEV feeds to `data/public`, never over the
    shipped fixtures, so offline determinism is preserved.
- **Consequences**: 105 tests green, `ruff`/`mypy` clean, seed/demo green. What-if comparisons are
  paired on common random numbers and provenance-tagged; framework gaps are auditable to control
  IDs; the LLM cannot originate a monetary figure; dashboards never present a bare point estimate.
  The system is feature-complete against `AGENTS.md`; live refresh is opt-in to keep tests and the
  default demo deterministic.
