# Sprint 3 Micro-Tasks

Legend: `[ ]` not started · `[~]` in progress · `[x]` done (green tests)
Task IDs are referenced by `context/state.jib` as `T3.xx`.

---

## Track A — Canonical contracts (Pydantic v2)

- [x] **T3.01** `app/schemas/common.py` — `AssetType`, `Exposure`, `FindingStatus`,
  `FindingType`, `ThreatType`, `ScenarioMode`, `ActionKind`, `PostureMetricName`,
  `Confidence`, `InputProvenance` StrEnums; `PERTBounds` (min ≤ mode ≤ max),
  `PERTParams` (+unit/source/confidence), `Effectiveness` (0–1),
  `DistributionSummary` (mean/p10/p50/p90/p95/p99), provenance mixin with warning text.
- [x] **T3.02** `app/schemas/asset.py` — `AssetBase` (all 10 domain fields), `AssetCreate`,
  `AssetResponse`(+id); criticality 1–5, non-negative money/counts.
- [x] **T3.03** `app/schemas/finding.py` — `FindingBase/Create/Response`, `PostureMetricBase/Create/Response`;
  cvss 0–10, epss 0–1, datetime parsing for date-only and ISO-Z inputs.
- [x] **T3.04** `app/schemas/scenario.py` — `LossComponentName`, `ThreatScenario` with
  `applies_to_asset_types`, `tef: PERTParams`, loss components, regulatory flag.
- [x] **T3.05** `app/schemas/action.py` — `ScenarioEffect`, `RemediationAction` with
  `cost_inr: PERTBounds`, effects, dependencies/exclusions, framework control IDs.
- [x] **T3.06** `app/schemas/priors.py` + `snapshot.py` — typed priors model (hazard,
  criticality, simulation, TEFs, loss magnitudes) and `RiskSnapshotResponse` with
  `input_hash`, `n_trials`, `seed`, `lec_points`, provenance.
- [x] **T3.07** `app/schemas/__init__.py` — re-export every public schema; import smoke test.

## Track B — Persistence

- [x] **T3.08** `app/models/asset.py` — `AssetRecord(SQLModel, table=True)` with indexed
  `business_unit` and `type`.
- [x] **T3.09** `app/models/finding.py` — `FindingRecord`, `PostureMetricRecord`;
  indexes on asset_id / source_tool / metric.
- [x] **T3.10** `app/models/scenario.py`, `control.py`, `snapshot.py` — scenario/action
  payload tables plus `RiskSnapshotRecord` with the 9 AGENTS.md fields.
- [x] **T3.11** `app/db.py` — `make_engine()` (SQLite check_same_thread=False), cached
  `get_engine()`, `init_db()`, `get_session()` dependency; in-memory support for tests.
- [x] **T3.12** `app/models/__init__.py` + `tests/api/test_phase3_db.py` — `create_all`,
  insert/query round-trip for all five tables, temp-file DB isolation.

## Track C — Catalog loading (pure core)

- [x] **T3.13** `app/core/catalogs.py` — `CatalogBundle` dataclass; `load_yaml()`,
  `load_catalogs(data_dir)` → typed `Priors`, scenarios, actions, deterministic SHA-256
  `input_hash` over raw YAML bytes; no FastAPI/SQLModel imports.
- [x] **T3.14** `data/frameworks/*.json` — minimal control-ID maps for NIST CSF 2.0,
  ISO/IEC 27001:2022, CIS v8, CERT-In 2022, DPDP 2023; IDs must match controls catalog.
- [x] **T3.15** `tests/core/test_phase3_catalogs.py` — all 6 scenarios / 7 actions load,
  enums validate, hash stable across calls, tampered YAML raises validation error.

## Track D — Ingestion & enrichment

- [x] **T3.16** `app/ingest/base.py` — `RowError`, `IngestionResult`, `Adapter` Protocol
  (source_tool + parse); aggregation helper `merge_results()`.
- [x] **T3.17** `app/ingest/normalise.py` — `parse_bool`, `parse_float`, `parse_datetime`,
  `normalise_finding()`, `normalise_posture_metric()` with precise `ValueError` messages.
- [x] **T3.18** `app/ingest/scanner.py` — Qualys/Nessus-style CSV adapter; maps
  `Finding_ID`, `Asset_ID`, `CVE`, `CVSS_Score`, `EPSS_Score`, `In_KEV`, dates; row errors.
- [x] **T3.19** `app/ingest/siem.py` — JSON `events[]` adapter → `TelemetryObservation`
  (threat type, observed events, timeframe years) for later Gamma-Poisson calibration.
- [x] **T3.20** `app/ingest/iam.py`, `edr.py`, `cspm.py` — three posture JSON adapters
  reusing one `PostureJsonAdapter` base; preserve `asset_id: org|unit:*|ast-*`.
- [x] **T3.21** `app/ingest/enrich.py` — offline EPSS CSV + KEV JSON join by `cve_id`;
  never overwrite a supplied higher-fidelity EPSS; enrichment counters in result.
- [x] **T3.22** `app/ingest/posture.py` — `posture_to_effectiveness()` maps
  mfa/edr/backup/patch/log metrics to bounded [0,1] control-effectiveness modifiers using
  priors (no inline magic numbers).
- [x] **T3.23** `tests/ingest/test_phase3_ingest.py` — every adapter against shipped fixtures;
  malformed row → `RowError` not exception; enrichment determinism; posture bounds.

## Track E — Wiring & validation

- [x] **T3.24** `app/api/deps.py` — cached catalog/session dependencies; no global mutable state.
- [x] **T3.25** `app/api/ingest.py` — `POST /api/ingest/{source}` (`scanner|siem|iam|edr|cspm`),
  multipart upload or raw text, returns counts + `RowError[]` + provenance.
- [x] **T3.26** `scripts/seed_db.py` — load `sample_assets.json` + 5 feeds into SQLite via
  adapters, upsert semantics, prints summary; update `Makefile seed`.
- [x] **T3.27** `app/main.py` — include ingest router, `init_db()` in lifespan, keep `/health`
  byte-compatible with Phase 0 tests.
- [x] **T3.28** `tests/api/test_phase3_ingest_api.py` — upload fixture via TestClient, assert
  persisted row counts and error payload shape.
- [x] **T3.29** Final gate — `pytest -q`, `ruff check .`, `mypy app`, `make seed`; append
  ADR-006 to `docs/decisions.md`; rewrite `context/state.jib` for Sprint 4.

---

---

# Sprint 4 (closed) — FAIR Quantification Engine

- [x] **T4.01** `app/core/quant/loss_model.py` — vectorised per-event loss components from
  `Priors` (PERT IR/recovery, per-record legal, lognormal reputation, Bernoulli regulatory),
  `per_event_loss_cap`; pure numpy, seeded generator, zero inline numeric assumptions.
- [x] **T4.02** `app/core/quant/scenario_sim.py` — per-scenario Poisson counts from EPSS/KEV
  hazard × TEF, CRN uniform vectors from `app.core.rng`, asset criticality multiplier.
- [x] **T4.03** `app/core/quant/aggregate.py` — `DistributionSummary`, LEC grid, VaR/TVaR,
  by-unit/by-asset rollups, scenario contributions.
- [x] **T4.04** `app/core/quant/cache.py` — scenario sample cache keyed by `input_hash` +
  scenario instance id; deterministic invalidation.
- [x] **T4.05** `app/core/quant/engine.py` — orchestrate catalogs + findings + optional action
  portfolio; emit `RiskSnapshotResponse`-compatible payload with provenance.
- [x] **T4.06** `tests/core/test_phase4_quant.py` — ≥ 10 tests: determinism, CRN stability,
  distribution quantiles, LEC monotonicity, cap respected, no single-point money.
- [x] **T4.07** `app/api/risk.py` — `GET /api/risk/summary` returns distribution summaries +
  provenance; register in `app/main.py`.
- [x] **T4.08** `tests/api/test_phase4_risk_api.py` — response contract and provenance checks.
- [x] **T4.09** `scripts/demo.py` — headline comparison table with INR-formatted ranges;
  `make demo` works.
- [x] **T4.10** Final gate: pytest / ruff / mypy / demo, ADR-007, rewrite encoded context.


---

# Sprint 5 (closed 2026-11-29) — Portfolio Optimisation

- [x] **T5.01** `app/core/optimize/action_model.py` — build per-scenario action combinations,
  applying PERT-mode effectiveness with posture modifiers and criticality-weighted asset scope;
  declared finding removals are carried into the evaluation engine.
- [x] **T5.02** `app/core/optimize/milp.py` — exact `scipy.optimize.milp` HiGHS formulation with
  budget, dependency, exclusion and effort constraints; paper-style linear benefit surrogate
  with a sourced pairwise-overlap penalty.
- [x] **T5.03** `app/core/optimize/baselines.py` — severity-first, KEV-first, greedy ratio and
  seeded random strategies with dependency-aware greedy repair.
- [x] **T5.04** `app/core/optimize/frontier.py` — budget sweep + geometric knee detection.
- [x] **T5.05** `app/core/optimize/brute_force.py` — exhaustive validation for at most 20 actions.
- [x] **T5.06** `app/core/optimize/compare.py` — run all strategies and evaluate with CRN MC;
  every monetary output is a `DistributionSummary`.
- [x] **T5.07** `tests/core/test_phase5_optimize.py` — feasibility, optimality, baselines, CRN,
  multiplicative effects, distribution-only money.
- [x] **T5.08** `/api/optimize/{actions,recommendation,frontier,compare,evaluate}` + tests.
- [x] **T5.09** Final gate: 80 tests green, `ruff`/`mypy` clean, seed/demo green, ADR-008, encoded
  context handoff for Sprint 6.

---

# Sprint 6 (closed 2026-11-29) — What-if, Frameworks, NLQ, Dashboards & Continuous Runs

Legend: `[x]` done (green tests). Task IDs are referenced by `context/state.jib` as `T6.xx`.

- [x] **T6.01** Sprint 6 contracts: `app/schemas/whatif.py` (`WhatIfTransform`, request/response),
  `framework.py` (framework maps + coverage statuses), `nlq.py` (audited query + tool calls),
  `events.py` (SSE snapshot event), `assets.py` (inventory); exported from `app/schemas/__init__.py`.
- [x] **T6.02** `app/core/scenarios/whatif.py` — pure copy-on-write transformations for
  criticality, finding status, scenario TEF and action effectiveness; unknown-id and bound
  validation; canonical transformed-input hash that invalidates baseline sample caches.
- [x] **T6.03** `app/core/frameworks/mapper.py` — pure loader for `data/frameworks/*.json` with
  deterministic digest; `covered`/`partial`/`gap` classification against a selected portfolio.
- [x] **T6.04** Shared API layer: `app/api/analysis.py` (row→canonical inputs, quantification
  runner, shared `ANALYSIS_CACHE`, defaults) and `app/api/scenario_service.py` (what-if service
  used by both HTTP and NLQ). Snapshot persistence centralised in `app/ingest/persist.py`
  (`upsert_snapshot`); `app/api/risk.py` now reuses it.
- [x] **T6.05** `GET /api/scenarios/catalog` and `POST /api/scenarios/what-if` — paired
  baseline/edited distributions on common random numbers plus a distribution-only residual
  portfolio; rejects unknown identifiers with `422`.
- [x] **T6.06** `GET /api/frameworks/maps` and `GET /api/frameworks/coverage`, plus
  `GET /api/assets`; framework and asset responses carry provenance/warning; coverage emits
  no monetary values.
- [x] **T6.07** NLQ: `app/nlq/rules.py` (no-LLM intent parsing), `tools.py` (deterministic dispatch
  for all nine intents with exact quotes), `agent.py` (tool-first answering, numeric-token
  validation, optional Anthropic paraphrase that falls back when it invents numbers) and
  `POST /api/nlq/query` with a full tool audit trail.
- [x] **T6.08** Server-rendered Jinja2 + Plotly.js dashboards in `app/web/` — executive,
  optimizer, scenarios, frameworks and assets — with a permanent assumption banner, range-only
  INR cards and vanilla JS fetch/SSE; static assets mounted in `app/main.py`.
- [x] **T6.09** Continuous runs: `app/scheduler.py` (one-shot + optional interval
  re-quantification, disabled by default) and `app/api/events.py` (`EventHub` + SSE
  `GET /api/events/risk`); new `enable_scheduler`, `sse_heartbeat_sec`, `llm_max_tokens` settings.
- [x] **T6.10** `scripts/fetch_public_data.py` — optional official EPSS/KEV refresh into
  `data/public` with `--dry-run`; shipped fixtures stay unchanged.
- [x] **T6.11** Sprint 6 tests: `tests/core/test_phase6_{scenarios,frameworks,nlq}.py`,
  `tests/api/test_phase6_api.py`, `tests/e2e/test_phase6_dashboards.py` — copy-on-write,
  deterministic hashing, coverage semantics, numeric validation, SSE fan-out, one-shot scheduler
  persistence, dashboards and provenance contracts.
- [x] **T6.12** Final gate: 105 tests green, `ruff`/`mypy` clean, seed/demo green, ADR-009,
  README/`.env.example` refresh and encoded Sprint-6-closed handoff.
