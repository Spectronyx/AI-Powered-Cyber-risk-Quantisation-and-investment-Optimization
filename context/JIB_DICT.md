# JIB Dictionary — decode `context/state.jib`

Compact session state for fast re-orientation. Only this file decodes the shorthand.
Human-readable truth lives in `plan.md` / `tasks.md` / `AGENTS.md`.

| Token | Meaning |
|---|---|
| `RQSTATE/3` | RiskOpt encoded state, schema version 3 |
| `S3-KICK` | Sprint 3 has just been kicked off |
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
| `M3a…M3e` | Sprint 3 task ranges T3.01–07, T3.08–12, T3.13–15, T3.16–23, T3.24–29 (closed) |
| `M4a…M4e` | Sprint 4 task ranges T4.01–02, T4.03–04, T4.05, T4.06, T4.07–10 |
| `ORD` | dependency chain; `NO_ADAPTER_BEFORE_SCHEMA=1` forbids writing adapters before their schemas |
| `DOD` | sprint definition of done |
| `NXT` | next sprint and its ordered internal dependencies |
| `CRN` | Common Random Numbers — required for before/after intervention simulations |
| `MONEY=DS-only` | never emit a bare rupee point estimate |

## Usage rule

At session start: read `context/state.jib`, then this dictionary, then only the files named by
the active task. At sprint close: rewrite `state.jib` in place (same token vocabulary) and
mark finished tasks in `tasks.md`. Do not add prose to `state.jib`.
