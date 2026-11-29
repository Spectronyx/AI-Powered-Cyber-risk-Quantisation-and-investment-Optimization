"""Application service shared by the what-if HTTP endpoint and NLQ tools."""

from sqlmodel import Session

from app.api.analysis import (
    ANALYSIS_CACHE,
    ModelInputs,
    load_model_inputs,
    make_request,
    require_assets,
    run_baseline,
)
from app.core.catalogs import CatalogBundle
from app.core.optimize import build_action_model, evaluate_portfolio, solve_milp
from app.core.quant import run_quantification, summarise_distribution
from app.core.scenarios import apply_what_if
from app.schemas.whatif import WhatIfRequest, WhatIfResponse


def run_what_if_analysis(
    session: Session,
    catalogs: CatalogBundle,
    payload: WhatIfRequest,
) -> WhatIfResponse:
    """Run baseline and edited models on shared draws, then optimise the edited state."""
    inputs = load_model_inputs(session)
    require_assets(inputs)

    transformed = apply_what_if(catalogs, inputs.assets, inputs.findings, payload)
    baseline = run_baseline(
        catalogs, inputs, payload.seed, payload.n_trials, payload.input_provenance
    )
    scenario_inputs = ModelInputs(
        assets=transformed.assets,
        findings=transformed.findings,
        posture=inputs.posture,
    )
    scenario_request = make_request(
        transformed.catalogs,
        scenario_inputs.assets,
        scenario_inputs.findings,
        payload.seed,
        payload.n_trials,
        payload.input_provenance,
    )
    scenario_result = run_quantification(scenario_request, ANALYSIS_CACHE)

    model = build_action_model(
        transformed.catalogs,
        scenario_result,
        transformed.assets,
        transformed.findings,
        inputs.posture,
    )
    solved = solve_milp(model, payload.budget_inr)
    evaluation = evaluate_portfolio(
        transformed.catalogs,
        scenario_request,
        scenario_result,
        model,
        "whatif",
        solved.selected_actions,
        payload.seed,
        ANALYSIS_CACHE,
    )

    delta = baseline.annual_losses - scenario_result.annual_losses
    by_scenario_delta = {
        scenario.id: summarise_distribution(
            baseline.by_scenario[scenario.id] - scenario_result.by_scenario[scenario.id]
        )
        for scenario in catalogs.scenarios
    }
    return WhatIfResponse(
        name=payload.name,
        seed=payload.seed,
        n_trials=payload.n_trials,
        budget_inr=payload.budget_inr,
        applied=transformed.applied,
        transformed_input_hash=transformed.input_hash,
        baseline_ale_summary=summarise_distribution(baseline.annual_losses),
        scenario_ale_summary=summarise_distribution(scenario_result.annual_losses),
        delta_ale_summary=summarise_distribution(delta),
        by_scenario_delta=by_scenario_delta,
        recommended_actions=solved.selected_actions,
        portfolio=evaluation.residual_ale_summary,
        portfolio_cost_summary=evaluation.cost_summary,
        portfolio_benefit_summary=evaluation.benefit_summary,
        input_provenance=payload.input_provenance,
    )
