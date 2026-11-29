# Sprint 3 Plan — Domain Contracts, Persistence, Catalogs & Ingestion

**Status:** starting 2026-11-29 · **Baseline:** ~30% complete (Phases 0–2 done, 17 tests green)
**Encoded session state:** `context/state.jib` (decode with `context/JIB_DICT.md`)

---

## 1. Sprint goal

Convert the existing *statistical foundation* into a **usable data pipeline**: canonical typed
contracts → SQLite persistence → catalog loading → multi-source ingestion with documented
row-level errors → a seedable local database. This is the last prerequisite before the
quantification engine can consume real/synthetic findings.

## 2. Why this phase is next

- `data/priors.yaml`, `threat_scenarios.yaml`, `controls_catalog.yaml` and all fixtures already
  exist and are validated by Phase 1/2 tests, but nothing loads them into typed domain objects.
- The generator writes fixtures to `data/fixtures/`; there is no adapter that reads them back.
- `AGENTS.md` requires `DistributionSummary` + provenance on every money response; those
  schemas do not exist yet, so any later API would violate the rules.
- `make demo` is broken because no data can be loaded into the DB.

## 3. Scope (in)

1. Pydantic v2 schemas: common enums/primitives, Asset, Finding, PostureMetric, ThreatScenario,
   RemediationAction, RiskSnapshot. Every money field is a `DistributionSummary` or a PERT
   with provenance — never a bare INR point estimate.
2. SQLModel tables + `app/db.py` engine/session factory; SQLite `riskopt.db`.
3. Pure catalog loader (`app/core/catalogs.py`) with deterministic `input_hash`, no FastAPI/DB imports.
4. Ingestion adapters: scanner CSV, SIEM JSON, IAM/EDR/CSPM posture JSON, EPSS/KEV enrichment,
   posture→control-effectiveness mapping. Row-level error collection, no silent drops.
5. Wiring: `app/api/ingest.py`, `scripts/seed_db.py`, `app/main.py` lifespan/DB init, `Makefile`.
6. Tests for each track; `docs/decisions.md` ADR-006; encoded context updated at sprint close.

## 4. Explicitly out of scope (next sprints)

- FAIR Monte Carlo quant engine (loss_model, scenario_sim, aggregate, engine, cache) → Sprint 4.
- MILP optimizer, baselines, frontier → Sprint 5.
- What-if, framework gap ranking, NLQ, SSE, dashboards → Sprint 6.
- Enterprise connectors, real EPSS/KEV downloads, LLM number generation (forbidden).

## 5. Execution order & dependency chain

```
schemas/common ─┬─> schemas/{asset,finding,scenario,action,snapshot,priors}
                ├─> models/* ─> db.py ─> api/deps.py ─> api/ingest.py
                ├─> core/catalogs.py ─> catalog tests
                └─> ingest/{base,normalise} ─> ingest/{scanner,siem,iam,edr,cspm,enrich,posture}
                                            ─> scripts/seed_db.py ─> Makefile/main wiring
```

Strict order: contracts → models → catalogs → adapters → wiring. Do **not** write an adapter
before the schemas it returns exist.

## 6. Engineering rules for this sprint

- All functions typed; Pydantic v2 for every boundary; `ruff check .` and `mypy app` clean.
- Pure core (`app/core/`) must not import FastAPI, SQLModel or DB modules.
- Determinism: catalog hash and all sampling use seeded `numpy.random.Generator` from `app.core.rng`.
- No numeric constants for priors in Python — read them from YAML catalogs.
- Money responses carry `input_provenance` and `assumption_warning` (schemas enforce the fields).
- Every adapter returns `IngestionResult` with `errors`; a bad row never aborts the batch.
- Tests alongside code; `pytest -q` green before marking any task done.

## 7. Definition of done

- `pytest -q` ≥ 40 tests passing (17 existing + ≥ 23 new).
- `ruff check .` and `mypy app` clean.
- `python -m app.synthetic.generator` still regenerates fixtures; `python scripts/seed_db.py`
  loads assets + all five tool feeds into `riskopt.db` with zero unexpected row errors.
- `GET /health` unchanged; `POST /api/ingest/{source}` accepts the shipped fixtures and reports
  counts + row errors.
- Context files updated with the new state at sprint close.

## 8. Risks / mitigations

| Risk | Mitigation |
|---|---|
| SQLModel + Pydantic v2 JSON column friction | Store complex catalog payloads as JSON strings; keep tables flat. |
| Fixture schema drift vs. canonical Finding | Normaliser maps explicit fixture column names; unknown columns ignored, missing required fields produce `RowError`. |
| Date formats (`2024-03-25` vs ISO-8601 `Z`) | `parse_datetime()` accepts both, normalises to timezone-aware UTC. |
| Enum coupling between YAML strings and Python enums | StrEnum values exactly match YAML; catalog load fails loudly on drift. |
| Mypy `Any` leakage from `yaml.safe_load` | `load_yaml()` returns `dict[str, Any]`; Pydantic validates at the single boundary. |

## 9. Sprint close / handoff

Sprint 3 closed with 42 tests green, `ruff`/`mypy` clean and `make seed` verified.
Sprint 4 micro-tasks are queued at the bottom of `tasks.md`; the encoded handoff state is in
`context/state.jib`. Next dependency chain:
`loss_model → scenario_sim → aggregate → engine/cache → risk API → demo`.

## 10. Sprint 4 close / handoff (2026-11-29)

Sprint 4 closed with 62 tests green, `ruff`/`mypy` clean, and `make demo` producing
CRN-based baseline vs. single-control ALE ranges. The pure quant core now exposes
`by_scenario` trial arrays so Sprint 5 can compute ΔEAL per action portfolio without
re-running the same random draws. Next dependency chain:
`action_model → milp → baselines → frontier → brute_force → compare → optimize API`.
Encoded handoff: `context/state.jib` (`S5-KICK`).

## 11. Sprint 5 close / handoff (2026-11-29)

Sprint 5 closed with 80 tests green, `ruff`/`mypy` clean, `make seed` and `make demo` green.
The pure optimisation core converts PERT-mode control effectiveness, observed posture and
criticality-weighted asset scope into per-scenario fractional loss reductions. HiGHS solves the
budget/effort/dependency/exclusion MILP with a sourced overlap penalty; five baselines, a budget
frontier with knee detection, and exhaustive validation provide comparison points. Every
strategy is re-evaluated through the FAIR engine with the same baseline CRN draws, and all money
leaves the core as `DistributionSummary`. The five `/api/optimize` endpoints carry provenance
and the mandatory assumption warning. Next dependency chain:
`what-if → framework mapper → NLQ tools/agent → Jinja2 + Plotly dashboards → scheduler`.
Encoded handoff: `context/state.jib` (`S6-KICK`).

## 12. Sprint 6 close / handoff (2026-11-29)

Sprint 6 closed with 105 tests green, `ruff`/`mypy` clean, `make seed` and `make demo` green.
The what-if engine applies criticality, finding-status, TEF and action-effectiveness edits to
detached Pydantic copies and fingerprints the transformed inputs so baseline Monte Carlo samples
can never be silently reused. Framework maps under `data/frameworks/` are validated and scored
`covered`/`partial`/`gap` against a selected portfolio without emitting money. The NLQ layer is
rules-first, dispatches nine deterministic tools, and allows an optional LLM only to paraphrase
exact quoted tool output — every numeric token in an answer must appear in the tool quotes or the
deterministic answer is substituted. Five server-rendered Jinja2 + Plotly dashboards show only
distribution summaries under a permanent assumption banner. Continuous re-quantification is
available via a disabled-by-default scheduler and an SSE stream of snapshot events. All money
continues to leave the system as `DistributionSummary` with provenance and warning. No further
sprint is currently scoped; the prototype is feature-complete against `AGENTS.md`.
Encoded handoff: `context/state.jib` (`S6-CLOSED`).
