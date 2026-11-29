# JIB Dictionary — decode `context/state.jib`

Compact session state for fast re-orientation. Only this file decodes the shorthand.
Human-readable truth lives in `plan.md` / `tasks.md` / `AGENTS.md`.

| Token | Meaning |
|---|---|
| `RQSTATE/3` | RiskOpt encoded state, schema version 3 |
| `S3-KICK` | Sprint 3 has just been kicked off |
| `S6-KICK` | Sprint 6 has just been kicked off (Sprint 5 closed) |
| `S6-CLOSED` | Sprint 6 is complete; prototype is feature-complete against `AGENTS.md` |
| `V/PY/SEED/NT/DB` | version / Python version / master seed / Monte Carlo trials / SQLAlchemy DB URL |
| `DONE` | Phases already completed; bracketed items are their deliverables |
| `P0` | scaffolding, config, `/health` |
| `P1` | priors, distributions, RNG, money formatting, hazard model |
| `P2` | synthetic org generator, fixtures, ADR-001…005 |
| `GREEN` | last verified test/lint/type state |
| `MISS` | files/directories required by AGENTS.md that are still absent |
| `NOW` | active sprint |
| `SCOPE` | ordered tracks of the active sprint (`>` = depends on) |
| `OUT` | explicitly out of scope this sprint |
| `A/F/PM/SC/AC/RS` | canonical domain entities: Asset, Finding, PostureMetric, ThreatScenario, RemediationAction, RiskSnapshot |
| `DS` | `DistributionSummary` — the ONLY legal money representation (mean, p10, p50, p90, p95, p99) |
| `PV/AW` | mandatory response fields `input_provenance` / `assumption_warning` |
| `PB/PP/EF` | `PERTBounds`, `PERTParams` (with source+confidence), effectiveness bounded to [0,1] |
| `CAB/CAT` | `CatalogBundle` and the pure `app/core/catalogs.py` loader |
| `AD/IR/RE` | adapter protocol, ingestion result aggregate, row-level error |
| `NR/ENR/POS` | normaliser, offline EPSS/KEV enrichment, posture-to-effectiveness mapping |
| `PE` | `PostureEffect` — bounded [0,1] multiplier on an action/threat effectiveness pair |
| `rowerr` | rejected source rows from seeding; zero expected for shipped fixtures |
| `LM/SS/AG/QE/QC` | loss model components, scenario simulation, aggregation, quant engine, scenario sample cache |
| `DEALLOC` | company loss simulated per scenario; unit/asset distributions are conservative weighted allocations |
| `AM/MILP/BL/FR/BF/CMP` | action combos, HiGHS MILP, baselines, budget frontier, brute-force validation, strategy comparison |
| `WI` | copy-on-write what-if over criticality/finding status/TEF/action effects; transformed-input hash defeats stale-sample reuse |
| `FWK` | framework mapper; `covered`=all mapped actions selected, `partial`=some, `gap`=none; no money emitted |
| `NLQ` | rules → deterministic tools → exact quotes → numeric-token validation → optional LLM paraphrase |
| `WEB` | Jinja2 + Plotly dashboards (executive/optimizer/scenarios/frameworks/assets) with permanent assumption banner |
| `SCH/SSE` | one-shot + interval re-quantification (disabled by default) and loop-bound `EventHub` snapshot fan-out |
| `PUB` | optional public EPSS/KEV fetch to `data/public`; shipped fixtures untouched |
| `M3a…M3e` | Sprint 3 task ranges T3.01–07, T3.08–12, T3.13–15, T3.16–23, T3.24–29 (closed) |
| `M4a…M4e` | Sprint 4 task ranges T4.01–02, T4.03–04, T4.05, T4.06, T4.07–10 |
| `M5a…M5d` | Sprint 5 task ranges T5.01–02, T5.03–05, T5.06–07, T5.08–09 (closed) |
| `M6a…M6d` | Sprint 6 task ranges T6.01–03, T6.04–06, T6.07–08, T6.09–12 (closed) |
| `ORD` | dependency chain; `NO_INLINE_PRIORS=1` forbids hard-coded numeric assumptions |
| `DOD` | sprint definition of done |
| `NXT` | next sprint and its ordered internal dependencies (`none` = feature-complete) |
| `CRN` | Common Random Numbers — required for before/after intervention simulations |
| `MONEY=DS-only` | never emit a bare rupee point estimate |

## Usage rule

At session start: read `context/state.jib`, then this dictionary, then only the files named by
the active task. At sprint close: rewrite `state.jib` in place (same token vocabulary) and
mark finished tasks in `tasks.md`. Do not add prose to `state.jib`.
