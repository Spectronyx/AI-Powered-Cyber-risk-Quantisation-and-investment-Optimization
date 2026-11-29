"""Portfolio-optimisation HTTP endpoints."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select

from app.api.deps import get_catalog_bundle, get_session
from app.config import settings
from app.core.catalogs import CatalogBundle
from app.core.optimize import (
    ActionModel,
    PortfolioEvaluation,
    budget_frontier,
    build_action_model,
    compare_strategies,
    cost_samples,
    evaluate_portfolio,
    is_feasible,
    solve_milp,
)
from app.core.quant import (
    QuantificationRequest,
    QuantificationResult,
    ScenarioSampleCache,
    ScenarioSimulation,
    run_quantification,
    summarise_distribution,
)
from app.models.asset import AssetRecord
from app.models.finding import FindingRecord, PostureMetricRecord
from app.schemas.asset import AssetCreate
from app.schemas.common import InputProvenance
from app.schemas.finding import FindingCreate, PostureMetricCreate
from app.schemas.optimize import (
    ActionEffectSummary,
    ActionOption,
    ActionsResponse,
    CompareResponse,
    ExplicitEvaluationResponse,
    FrontierPointResponse,
    FrontierResponse,
    PortfolioEvaluationRequest,
    PortfolioResponse,
    RecommendationResponse,
)

router = APIRouter(prefix="/api/optimize", tags=["Optimization"])

_CACHE: ScenarioSampleCache[ScenarioSimulation] = ScenarioSampleCache(max_entries=128)


def _load_inputs(
    session: Session,
) -> tuple[list[AssetCreate], list[FindingCreate], list[PostureMetricCreate]]:
    assets = [
        AssetCreate.model_validate(row.model_dump()) for row in session.exec(select(AssetRecord))
    ]
    findings = [
        FindingCreate.model_validate(row.model_dump())
        for row in session.exec(select(FindingRecord))
    ]
    posture = [
        PostureMetricCreate.model_validate(row.model_dump())
        for row in session.exec(select(PostureMetricRecord))
    ]
    return assets, findings, posture


def _default_budget(catalogs: CatalogBundle) -> float:
    """Neutral default: the mode cost of every catalogued action."""
    return float(sum(action.cost_inr.mode for action in catalogs.actions))


def _prepare(
    session: Session,
    catalogs: CatalogBundle,
    n_trials: int,
    seed: int,
    provenance: InputProvenance,
) -> tuple[QuantificationRequest, QuantificationResult, ActionModel]:
    assets, findings, posture = _load_inputs(session)
    if not assets:
        raise HTTPException(
            status_code=422,
            detail="No assets in the database; run `make seed` first.",
        )
    request = QuantificationRequest(
        catalogs=catalogs,
        assets=assets,
        findings=findings,
        seed=seed,
        n_trials=n_trials,
        input_provenance=provenance,
        created_at=datetime.now(UTC),
    )
    baseline = run_quantification(request, _CACHE)
    model = build_action_model(catalogs, baseline, assets, findings, posture)
    return request, baseline, model


def _portfolio_response(evaluation: PortfolioEvaluation) -> PortfolioResponse:
    """Convert a pure-core evaluation into the distribution-only HTTP contract."""
    return PortfolioResponse(
        strategy=evaluation.strategy,
        action_ids=evaluation.action_ids,
        cost_summary=evaluation.cost_summary,
        benefit_summary=evaluation.benefit_summary,
        net_benefit_summary=evaluation.net_benefit_summary,
        residual_ale_summary=evaluation.residual_ale_summary,
        baseline_ale_summary=evaluation.baseline_ale_summary,
        by_scenario_residual=dict(evaluation.by_scenario_residual),
    )


@router.get("/actions", response_model=ActionsResponse, summary="List optimisable controls")
def list_actions(
    session: Session = Depends(get_session),
    catalogs: CatalogBundle = Depends(get_catalog_bundle),
    n_trials: int = Query(default=1000, ge=1, le=50_000),
    seed: int = Query(default=settings.seed),
    input_provenance: InputProvenance = Query(default=InputProvenance.SYNTHETIC),
) -> ActionsResponse:
    """Expose each action's modelled cost distribution and scenario effects."""
    _, _, model = _prepare(session, catalogs, n_trials, seed, input_provenance)
    options: list[ActionOption] = []
    for profile in model.profiles:
        cost = cost_samples(catalogs, frozenset({profile.action_id}), seed, n_trials)
        options.append(
            ActionOption(
                id=profile.action_id,
                name=profile.name,
                kind=next(
                    action.kind for action in catalogs.actions if action.id == profile.action_id
                ),
                cost_summary=summarise_distribution(cost),
                effort_hours=profile.effort_hours,
                effects=tuple(
                    ActionEffectSummary(scenario_id=sid, effectiveness=value)
                    for sid, value in sorted(profile.effects.items())
                ),
                depends_on=profile.depends_on,
                excludes=profile.excludes,
            )
        )
    return ActionsResponse(actions=tuple(options), input_provenance=input_provenance)


@router.get(
    "/recommendation",
    response_model=RecommendationResponse,
    summary="Solve the MILP budget allocation",
)
def recommendation(
    session: Session = Depends(get_session),
    catalogs: CatalogBundle = Depends(get_catalog_bundle),
    budget_inr: float | None = Query(default=None, ge=0.0),
    effort_limit_hours: float | None = Query(default=None, ge=0.0),
    n_trials: int = Query(default=1000, ge=1, le=50_000),
    seed: int = Query(default=settings.seed),
    input_provenance: InputProvenance = Query(default=InputProvenance.SYNTHETIC),
) -> RecommendationResponse:
    """Return the MILP portfolio and its CRN-evaluated loss distributions."""
    budget = _default_budget(catalogs) if budget_inr is None else float(budget_inr)
    request, baseline, model = _prepare(
        session, catalogs, n_trials, seed, input_provenance
    )
    try:
        solved = solve_milp(model, budget, effort_limit_hours)
        evaluation = evaluate_portfolio(
            catalogs, request, baseline, model, "milp", solved.selected_actions, seed, _CACHE
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return RecommendationResponse(
        seed=seed,
        n_trials=n_trials,
        budget_inr=budget,
        effort_limit_hours=effort_limit_hours,
        status=solved.status,
        solver_message=solved.message,
        selected_actions=solved.selected_actions,
        portfolio=_portfolio_response(evaluation),
        input_provenance=input_provenance,
    )


@router.get(
    "/frontier",
    response_model=FrontierResponse,
    summary="Sweep budgets and locate the knee",
)
def frontier(
    session: Session = Depends(get_session),
    catalogs: CatalogBundle = Depends(get_catalog_bundle),
    max_budget_inr: float | None = Query(default=None, ge=0.0),
    points: int | None = Query(default=None, ge=2, le=50),
    effort_limit_hours: float | None = Query(default=None, ge=0.0),
    n_trials: int = Query(default=1000, ge=1, le=50_000),
    seed: int = Query(default=settings.seed),
    input_provenance: InputProvenance = Query(default=InputProvenance.SYNTHETIC),
) -> FrontierResponse:
    """Solve and evaluate the frontier; each point carries full loss distributions."""
    ceiling = _default_budget(catalogs) if max_budget_inr is None else float(max_budget_inr)
    request, baseline, model = _prepare(
        session, catalogs, n_trials, seed, input_provenance
    )
    try:
        points_solved = budget_frontier(model, ceiling, points, effort_limit_hours)
        response_points = tuple(
            FrontierPointResponse(
                budget_inr=point.budget_inr,
                selected_actions=point.selected_actions,
                status=point.status,
                portfolio=_portfolio_response(
                    evaluate_portfolio(
                        catalogs,
                        request,
                        baseline,
                        model,
                        "frontier",
                        point.selected_actions,
                        seed,
                        _CACHE,
                    )
                ),
                is_knee=point.is_knee,
                knee_distance=point.knee_distance,
            )
            for point in points_solved
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    knee_index = next(
        (index for index, point in enumerate(response_points) if point.is_knee), None
    )
    return FrontierResponse(
        seed=seed,
        n_trials=n_trials,
        max_budget_inr=ceiling,
        knee_index=knee_index,
        points=response_points,
        input_provenance=input_provenance,
    )


@router.get(
    "/compare",
    response_model=CompareResponse,
    summary="Compare MILP, baselines and brute force",
)
def compare(
    session: Session = Depends(get_session),
    catalogs: CatalogBundle = Depends(get_catalog_bundle),
    budget_inr: float | None = Query(default=None, ge=0.0),
    effort_limit_hours: float | None = Query(default=None, ge=0.0),
    n_trials: int = Query(default=1000, ge=1, le=50_000),
    seed: int = Query(default=settings.seed),
    input_provenance: InputProvenance = Query(default=InputProvenance.SYNTHETIC),
    include_brute_force: bool = Query(default=True),
) -> CompareResponse:
    """Evaluate every strategy on identical Monte Carlo draws."""
    budget = _default_budget(catalogs) if budget_inr is None else float(budget_inr)
    request, baseline, model = _prepare(
        session, catalogs, n_trials, seed, input_provenance
    )
    try:
        evaluations = compare_strategies(
            catalogs,
            model,
            request,
            baseline,
            budget,
            effort_limit_hours,
            _CACHE,
            include_brute_force,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    responses = tuple(_portfolio_response(item) for item in evaluations)
    best = max(responses, key=lambda item: item.net_benefit_summary.mean)
    return CompareResponse(
        seed=seed,
        n_trials=n_trials,
        budget_inr=budget,
        strategies=responses,
        best_strategy_by_mean_net_benefit=best.strategy,
        input_provenance=input_provenance,
    )


@router.post(
    "/evaluate",
    response_model=ExplicitEvaluationResponse,
    summary="Evaluate an explicit portfolio",
)
def evaluate_portfolio_endpoint(
    payload: PortfolioEvaluationRequest,
    session: Session = Depends(get_session),
    catalogs: CatalogBundle = Depends(get_catalog_bundle),
    input_provenance: InputProvenance = Query(default=InputProvenance.SYNTHETIC),
) -> ExplicitEvaluationResponse:
    """Evaluate a caller-supplied action list with mandatory provenance metadata."""
    request, baseline, model = _prepare(
        session,
        catalogs,
        payload.n_trials,
        payload.seed,
        input_provenance,
    )
    known = {profile.action_id for profile in model.profiles}
    unknown = sorted(set(payload.action_ids) - known)
    if unknown:
        raise HTTPException(status_code=422, detail=f"unknown action ids: {unknown}")
    selected = frozenset(payload.action_ids)
    if not is_feasible(model, selected, payload.budget_inr, payload.effort_limit_hours):
        raise HTTPException(status_code=422, detail="portfolio violates budget or policy")
    try:
        evaluation = evaluate_portfolio(
            catalogs,
            request,
            baseline,
            model,
            "explicit",
            sorted(selected),
            payload.seed,
            _CACHE,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ExplicitEvaluationResponse(
        portfolio=_portfolio_response(evaluation),
        input_provenance=input_provenance,
    )
