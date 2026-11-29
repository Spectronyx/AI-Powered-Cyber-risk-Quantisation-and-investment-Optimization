# Codebase guide — how to read 9,350 lines without drowning

This is a map, not a tutorial. Read it once, then follow the passes in order. The goal is to
hold the whole system in your head by understanding **two engines and four shells**, not by
reading every file.

**Measured size** (commit `27e7ead`): 9,350 lines of Python across 72 committed files, plus 698
lines of HTML/JS/CSS/JSON. The largest single file is 429 lines; there is no 5,000-line monster.
The intimidating number is the *count* of small files, not their individual complexity.

---

## 1. The one-sentence mental model

> Canonical records → **FAIR Monte Carlo** turns uncertainty into a rupee *distribution* →
> **HiGHS MILP** picks controls against that distribution → everything else is a shell that
> serves, explains, or edits those two engines.

If you remember nothing else, remember this pipeline:

```text
fixtures / adapters ──► canonical Pydantic records ──► SQLite
                                    │
                                    ▼
                        quant engine (FAIR, Monte Carlo)
                        distributions, not point values
                                    │
                    ┌───────────────┴────────────────┐
                    ▼                                ▼
            MILP optimiser                    what-if / framework mapper
        (which controls to fund)             (what changes if inputs change)
                    │                                │
                    └───────────────┬────────────────┘
                                    ▼
                  API ──► dashboards / NLQ / SSE / scheduler
```

---

## 2. Decomposition: the six layers

Read this table left-to-right as "what depends on what". LOC are real measured counts.

| # | Layer | LOC | Key files | Job |
|---|:---:|---:|:---|:---|
| 0 | **Contracts & config** | 936 | `app/schemas/` (866), `config.py` (36), `db.py` (52) | The vocabulary. Every money value is `DistributionSummary`; every response carries provenance + warning. |
| 1 | **Data in** | 1,276 | `app/synthetic/` (429), `app/ingest/` (724), `app/models/` (123) | Generate or read telemetry → normalise → upsert canonical rows. |
| 2a | **Engine A — quantify** | 765 + part of 516 | `app/core/quant/` (6 files), `core/distributions.py`, `core/hazard.py`, `core/rng.py`, `core/money.py` | Turn findings + priors into annual-loss distributions, LEC, VaR/TVaR. |
| 2b | **Engine B — optimise** | 958 | `app/core/optimize/` (7 files) | Turn a baseline loss distribution into a selected control portfolio under constraints. |
| 2c | **Pure transformations** | 416 | `core/scenarios/whatif.py` (249), `core/frameworks/mapper.py` (145) | Re-run with edited inputs; score control coverage. Both copy-on-write. |
| 3 | **API shell** | 1,030 | `app/api/` (13 files) | Translate HTTP + SQL rows into pure-engine calls. Shared helpers: `analysis.py`, `scenario_service.py`. |
| 4 | **Presentation / query shell** | 900 | `app/nlq/` (813), `app/web/` (87) | Audited natural-language answers; five server-rendered dashboards. |
| 5 | **Continuous / entry** | 169 | `scheduler.py` (97), `main.py` (72) | Opt-in re-quantification, SSE broadcast, router wiring. |
| — | **Tests** | 2,021 | `tests/` (21 files) | The executable specification. Read them alongside each layer. |

### The dependency direction (measured from imports)

```text
app/schemas   (leaf — imports no other app module)
     ▲
     │
app/ingest ──► app/models
     ▲
     │
app/core ────► app/schemas  (+ one *pure* helper from app/ingest/posture.py)
     ▲
     │
app/api ─────► app/core, app/ingest, app/models, app/schemas
     ▲
     ├──► app/nlq ──► app/api, app/core, app/schemas
     ├──► app/web ──► app/api
     └──► app/main / app/scheduler
```

**Rule of thumb:** if a file imports FastAPI or SQLModel, it is a *shell*. If it does not, it is
an *engine* and can be understood in isolation with pure inputs and outputs. The one exception
worth knowing: `core/optimize/action_model.py` imports `ingest/posture.py`, but that helper is
pure math — no DB, no HTTP.

---

## 3. The reading plan — eight passes

Do them in this order. Each pass has a "you are done when…" check so you know when to move on.

### Pass 0 — Establish the ground rules (15 min)
Read `AGENTS.md` sections 0 and 3, then `docs/decisions.md` ADR-001…009 titles only.
- **Done when:** you can state the five non-negotiables: typed contracts, no inline magic numbers,
  distribution-only money, one seeded RNG, honest provenance.

### Pass 1 — Learn the vocabulary (45 min)
`app/schemas/common.py` → `priors.py` → `asset.py` → `finding.py` → `scenario.py` → `action.py`.
Focus on three types: `DistributionSummary`, `PERTBounds`/`Effectiveness`, `ProvenanceMixin`.
- **Done when:** you can explain why `mean` alone is never enough and what `Effectiveness` bounds.

### Pass 2 — See where numbers come from (20 min)
Open `data/priors.yaml`. Every `min/mode/max` has `source` and `confidence`.
Then `app/core/catalogs.py` (88 lines) — the typed loader that hashes the files into `input_hash`.
- **Done when:** you can trace one number (e.g. `kev_floor`) from YAML → Pydantic → simulation.

### Pass 3 — The deterministic spine (30 min)
`core/rng.py` (47) → `core/money.py` (62) → `core/distributions.py` (179).
These are small, pure, and Everything Else calls them. Note `get_rng`, `derive_scenario_seed`,
`generate_uniform_vector` (Common Random Numbers), `pert`, and `format_inr`.
- **Done when:** you can explain how two runs with the same seed produce byte-identical outputs,
  and why CRN makes a before/after comparison paired rather than independent.

### Pass 4 — Follow one piece of data (60 min)
`app/synthetic/generator.py` (429 — skim the output contract, don't read line by line) →
one adapter, e.g. `app/ingest/scanner.py` → `normalise.py` (205) → `enrich.py` →
`posture.py` → `persist.py` → `app/models/asset.py`.
Then read `tests/ingest/test_phase3_ingest.py` to see the expected shapes.
- **Done when:** you can describe the journey of one scanner row into a `FindingCreate`.

### Pass 5 — Engine A: quantification (90 min — the heart)
Read **in call order**, not alphabetically:
1. `core/hazard.py` — EPSS / KEV / CVSS → event frequency.
2. `core/quant/loss_model.py` — six loss components per event, capped.
3. `core/quant/scenario_sim.py` (177) — Poisson events + vectorised losses + CRN.
4. `core/quant/aggregate.py` (105) — `summarise_distribution`, LEC, VaR/TVaR, allocations.
5. `core/quant/cache.py` (76) — key = input_hash + scenario + seed + n_trials + factor digest.
6. `core/quant/engine.py` (238) — orchestrator: builds requests, loops scenarios, writes `QuantificationResult`.

Then `tests/core/test_phase4_quant.py` (214) as the spec.
- **Done when:** you can follow one scenario from threat event frequency to a six-quantile INR summary,
  and say exactly what the cache key prevents.

### Pass 6 — Engine B: optimisation (90 min)
1. `core/optimize/action_model.py` (262) — effectiveness × posture × criticality share → per-scenario retention.
2. `core/optimize/milp.py` (206) — HiGHS: maximise linear benefit − λ·overlap, hard budget/effort/dependency/exclusion constraints.
3. `core/optimize/baselines.py` — severity-first, KEV-first, greedy ratio, seeded random.
4. `core/optimize/compare.py` (175) — re-evaluate every strategy on the **same** CRN draws.
5. `core/optimize/frontier.py` (81) — budget sweep + geometric knee.
6. `core/optimize/brute_force.py` — exhaustive validation for n ≤ 20.

Then `tests/core/test_phase5_optimize.py` (283, the largest test file).
- **Done when:** you can explain why the MILP objective is a *surrogate* and how brute force validates it.

### Pass 7 — The shells (90 min)
`app/main.py` (72) first — it is the table of contents: routers, static mount, lifespan.
Then, in order:
- `api/deps.py` (20) → `api/analysis.py` (shared loader + cache) → `api/risk.py` → `api/optimize.py` (334).
- `core/scenarios/whatif.py` (249) → `api/scenario_service.py` → `api/scenarios.py`.
- `core/frameworks/mapper.py` (145) → `api/frameworks.py`.
- `nlq/rules.py` (185) → `nlq/tools.py` (396) → `nlq/agent.py` (215) → `api/nlq.py`.
- `api/events.py` → `scheduler.py` → `web/routes.py` (87) → templates.

Finish with `tests/api/test_phase6_api.py` and `tests/e2e/test_phase6_dashboards.py`.
- **Done when:** you can name the one service that both HTTP and NLQ reuse for what-if
  (`app/api/scenario_service.py`), and why an LLM answer is rejected if it contains an unquoted number.

---

## 4. Three end-to-end traces to run in your head (or with a debugger)

**A. `GET /api/risk/summary?n_trials=1000`**
`main.py` router → `risk.py` loads rows via `analysis.py` → `make_request` →
`run_quantification` (cache lookup) → scenario sim → `summarise_distribution` →
`RiskSnapshotResponse` → `upsert_snapshot`. Output: distributions + provenance + warning.

**B. `GET /api/optimize/recommendation?budget_inr=10000000`**
`optimize.py` → baseline quant → `build_action_model` → `solve_milp` →
`evaluate_portfolio` on the *same* CRN draws → cost / benefit / residual distributions.

**C. `POST /api/nlq/query` — "what should we fund at budget 1 crore"**
`rules.py` extracts intent + ₹1 Cr → `agent.py` picks the `recommendation` tool →
`tools.py` calls the same engines as B → returns exact `quotes` →
`validate_numeric_quoting` checks every number in the answer → response includes `tool_calls`.

---

## 5. Invariants to hold in your head while reading

1. **Money is always `DistributionSummary`** — `mean, p10, p50, p90, p95, p99`. No bare rupee scalar.
2. **Every numeric assumption lives in `data/priors.yaml`** with `source` + `confidence`.
3. **One seeded generator**; CRN for any before/after comparison.
4. **Pure cores** do not import FastAPI or SQLModel.
5. **Every money-bearing response** carries `input_provenance` and `assumption_warning`.

When a file feels confusing, ask: *what are its inputs, what pure transform does it apply, and
what type comes out?* That question resolves nearly every module here.

---

## 6. The biggest files — read these last

| File | LOC | Why it is long | How to read it |
|:---|---:|:---|:---|
| `app/synthetic/generator.py` | 429 | Creates a realistic org across many entity types | Skim the function names and the fixture outputs; do not memorise details. |
| `app/nlq/tools.py` | 396 | Nine tool implementations, each mirroring an API endpoint | Read one tool (`_risk_summary`) and `_recommendation`; the rest repeat the pattern. |
| `app/api/optimize.py` | 334 | Five endpoints with shared setup | Read one endpoint; the others differ only in which core function they call. |
| `tests/core/test_phase5_optimize.py` | 283 | Exhaustive spec of optimiser edge cases | Use as a lookup, not a cover-to-cover read. |
| `core/optimize/action_model.py` | 262 | Many small coefficient helpers | Read the top-level `build_action_model` first, then helpers on demand. |
| `core/scenarios/whatif.py` | 249 | Four independent transformations + hashing | Read `apply_what_if` first; the private `_transform_*` functions are self-contained. |
| `core/quant/engine.py` | 238 | Orchestration of Pass 5 modules | Read last in engine A, once the modules it calls are familiar. |

**Skip entirely on the first pass:** `app/web/templates/*`, `app/web/static/style.css`,
`scripts/fetch_public_data.py`, and `context/state.jib` (an encoded handoff, decoded by
`context/JIB_DICT.md`).

---

## 7. Suggested schedule

| Day | Pass | Outcome |
|:---:|:---|:---|
| 1 | 0–2 | Fluent in the vocabulary and where every number comes from |
| 2 | 3–4 | Understand determinism and the data pipeline |
| 3 | 5 | Can explain FAIR quantification end to end |
| 4 | 6 | Can explain what MILP chooses and why it is compared with CRN |
| 5 | 7 + traces | Can navigate any endpoint or NLQ question to the engine that answers it |

After day 5, pick a small change (a new baseline strategy, a new framework JSON, a new NLQ tool)
and add it with a test — that is the fastest way to turn the map into working knowledge.
