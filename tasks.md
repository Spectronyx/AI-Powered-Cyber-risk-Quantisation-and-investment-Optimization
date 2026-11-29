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

# Sprint 4 (queued, not started) — FAIR Quantification Engine

- [ ] **T4.01** `app/core/quant/loss_model.py` — vectorised per-event loss components from
  `Priors` (PERT IR/recovery, per-record legal, lognormal reputation, Bernoulli regulatory),
  `per_event_loss_cap`; pure numpy, seeded generator, zero inline numeric assumptions.
- [ ] **T4.02** `app/core/quant/scenario_sim.py` — per-scenario Poisson counts from EPSS/KEV
  hazard × TEF, CRN uniform vectors from `app.core.rng`, asset criticality multiplier.
- [ ] **T4.03** `app/core/quant/aggregate.py` — `DistributionSummary`, LEC grid, VaR/TVaR,
  by-unit/by-asset rollups, scenario contributions.
- [ ] **T4.04** `app/core/quant/cache.py` — scenario sample cache keyed by `input_hash` +
  scenario instance id; deterministic invalidation.
- [ ] **T4.05** `app/core/quant/engine.py` — orchestrate catalogs + findings + optional action
  portfolio; emit `RiskSnapshotResponse`-compatible payload with provenance.
- [ ] **T4.06** `tests/core/test_phase4_quant.py` — ≥ 10 tests: determinism, CRN stability,
  distribution quantiles, LEC monotonicity, cap respected, no single-point money.
- [ ] **T4.07** `app/api/risk.py` — `GET /api/risk/summary` returns distribution summaries +
  provenance; register in `app/main.py`.
- [ ] **T4.08** `tests/api/test_phase4_risk_api.py` — response contract and provenance checks.
- [ ] **T4.09** `scripts/demo.py` — headline comparison table with INR-formatted ranges;
  `make demo` works.
- [ ] **T4.10** Final gate: pytest / ruff / mypy / demo, ADR-007, rewrite encoded context.
