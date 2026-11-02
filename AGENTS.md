# STANDING PROJECT RULES: Continuous Cyber Risk Quantification and Budget Optimisation (SIH26105)

## 0. ROLE AND NON-NEGOTIABLE RULES

You are a senior backend and quantitative-risk engineer. Build a production-quality prototype in **Python 3.11 + FastAPI**.

Rules that apply to every file you write:

1. **Type hints everywhere.** Pydantic v2 for all request/response/domain schemas. `ruff` and `mypy --strict`-friendly code.
2. **No placeholder code, no `TODO`, no `pass` stubs, no fake "magic numbers" inline.** Every numeric assumption lives in `data/priors.yaml` with `source`, `confidence` (low/med/high) and `min/mode/max`.
3. **Never present a single-point rupee figure.** Every monetary output is a distribution summary: `mean, p10, p50, p90, p95, p99`. The API and dashboard must always return and show the range.
4. **Determinism:** all randomness goes through one seeded `numpy.random.Generator` factory. Same seed + same inputs = identical outputs.
5. **Honesty about inputs:** the system is demonstrated on synthetic and public data. Every API response that contains money includes `"input_provenance": "synthetic|public_prior|ingested"` and `"assumption_warning"` text. The dashboard shows a permanent banner: "Inputs are modelled assumptions. The decision logic is what is being demonstrated."
6. **The LLM never generates numbers.** Any natural-language layer must call the deterministic engines as tools and quote their outputs.
7. **All money is INR (float64 internally).** Provide `format_inr()` that renders lakh/crore (for example `₹4.82 Cr`, `₹37.5 L`).
8. **Write tests alongside code.** A phase is not done until `pytest -q` is green.
9. **Keep functions small and pure where possible;** the quantification and optimisation cores must have **no FastAPI or DB imports** so they are unit-testable.

Terminology: "quantification" in this project means **cyber risk quantification** (converting risk to annualised loss in rupees using a FAIR-style model and Monte Carlo).

---

## 1. TECH STACK

- fastapi, uvicorn[standard], pydantic v2, pydantic-settings
- sqlmodel (SQLite file `riskopt.db`)
- numpy, scipy (`scipy.optimize.milp` HiGHS is the MILP solver; `scipy.stats` for distributions), pandas
- pyyaml, jinja2, python-multipart, httpx, apscheduler
- anthropic (optional, only for the NL query layer)
- pytest, pytest-asyncio, hypothesis, ruff, mypy
- Frontend: server-rendered Jinja2 + Plotly.js (CDN) + vanilla JS. No Node build step.

---

## 2. REPOSITORY LAYOUT

```
riskopt/
  pyproject.toml
  Makefile                      # install, run, test, lint, demo, seed
  README.md                     # includes Limitations section (see 9)
  .env.example
  data/
    priors.yaml                 # all assumptions with provenance
    threat_scenarios.yaml       # scenario catalogue
    controls_catalog.yaml       # remediation/control catalogue
    frameworks/                 # one JSON per framework mapping
    fixtures/
      epss_sample.csv           # offline EPSS sample
      kev_sample.json           # offline CISA KEV sample
      sample_scanner.csv
      sample_siem.json
      sample_iam.json
      sample_edr.json
      sample_cspm.json
  app/
    main.py                     # app factory, routers, lifespan, scheduler start
    config.py                   # pydantic-settings
    db.py                       # engine, session dependency, create_all
    models/                     # SQLModel tables
      asset.py finding.py control.py scenario.py action.py snapshot.py
    schemas/                    # API pydantic schemas (request/response)
    core/                       # PURE logic, no FastAPI/DB imports
      rng.py                    # seeded generator factory, CRN helpers
      money.py                  # format_inr, crore/lakh helpers
      distributions.py          # PERT, lognormal-from-CI, gamma-Poisson update
      hazard.py                 # EPSS -> hazard conversion
      quant/
        loss_model.py           # loss magnitude components
        scenario_sim.py         # per-scenario Monte Carlo
        aggregate.py            # roll-ups, LEC, VaR/TVaR, contributions
        engine.py               # orchestrates full quantification run
        cache.py                # per-scenario sample cache for incremental re-runs
      optimize/
        action_model.py         # build per-scenario action combos
        milp.py                 # exact MILP formulation
        baselines.py            # severity-first, KEV-first, greedy ratio, random
        frontier.py             # budget sweep + knee detection
        brute_force.py          # exhaustive solver for validation (n <= 20)
        compare.py              # runs all strategies, evaluates with MC
      scenarios/
        whatif.py               # what-if transformations
      frameworks/
        mapper.py               # coverage and gap computation
    ingest/
      base.py                   # Adapter protocol, row-level error collection
      scanner.py siem.py iam.py edr.py cspm.py
      enrich.py                 # EPSS + KEV join
      normalise.py              # to canonical Finding / PostureMetric
      posture.py                # posture metrics -> control effectiveness
    synthetic/
      generator.py              # synthetic org generator
    nlq/
      tools.py                  # tool schemas + dispatch to engines
      agent.py                  # LLM tool-calling loop (optional)
      rules.py                  # no-LLM fallback intent parser
    api/
      assets.py ingest.py risk.py optimize.py scenarios.py frameworks.py nlq.py reports.py health.py
    web/
      templates/ (base.html, executive.html, optimizer.html, scenarios.html, frameworks.html, assets.html)
      static/ (app.js, style.css)
    scheduler.py                # continuous re-quantification job
  scripts/
    fetch_public_data.py        # downloads real EPSS + KEV (optional, online)
    demo.py                     # headline demo, prints comparison table
  tests/
    core/ ingest/ api/ e2e/
```

---

## 3. DOMAIN MODEL (canonical schemas)

- **Asset**: `id, name, type (web_app|database|endpoint_fleet|identity_provider|cloud_workload|network_device|ot_system), business_unit, criticality (1-5), internet_facing (bool), records_held (int), revenue_per_hour_inr, downtime_tolerance_hours, owner`.
- **Finding** (normalised from any tool): `id, asset_id, source_tool, cve_id|null, title, cvss (0-10)|null, epss_30d (0-1)|null, in_kev (bool), exposure (internet|internal|isolated), status (open|remediated|accepted), first_seen, last_seen, finding_type (vulnerability|misconfiguration|identity_weakness|coverage_gap)`.
- **PostureMetric**: `asset_id|org, metric (mfa_coverage|edr_coverage|patch_sla_compliance|backup_tested|log_coverage|privileged_accounts_without_mfa|public_buckets), value (0-1 or count), source_tool, observed_at`.
- **ThreatScenario** (from `threat_scenarios.yaml`): `id, name (ransomware|data_exfiltration|account_takeover|ddos|insider_misuse|third_party_compromise), applies_to_asset_types, mode (vuln_driven|control_driven), tef (PERT events/year), loss_components[], regulatory_applicable (bool)`.
- **RemediationAction** (from `controls_catalog.yaml` plus generated patch actions): `id, name, kind (patch_bundle|control|process), cost_inr (PERT), effort_hours, removes_findings[], scenario_effects[{scenario_id|threat_type, asset_scope, effectiveness (Beta or PERT 0-1)}], depends_on[], excludes[], framework_controls[]`.
- **RiskSnapshot** (DB): `id, created_at, run_id, org_ale_summary (json), by_unit (json), by_asset (json), lec_points (json), input_hash, n_trials, seed`.
