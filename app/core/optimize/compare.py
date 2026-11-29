"""Compare optimisation strategies using the same Monte Carlo draws (CRN)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.core.catalogs import CatalogBundle
from app.core.distributions import pert
from app.core.optimize.action_model import ActionModel, retention_factors
from app.core.optimize.baselines import run_baselines
from app.core.optimize.brute_force import brute_force_optimum
from app.core.optimize.milp import solve_milp
from app.core.quant.aggregate import summarise_distribution
from app.core.quant.cache import ScenarioSampleCache
from app.core.quant.engine import QuantificationRequest, QuantificationResult, run_quantification
from app.core.quant.scenario_sim import ScenarioSimulation
from app.core.rng import derive_scenario_seed, generate_uniform_vector, get_rng
from app.schemas.common import DistributionSummary
from app.schemas.finding import FindingCreate

MILP_STRATEGY = "milp"
BASELINE_STRATEGY = "baseline"
BRUTE_FORCE_STRATEGY = "brute_force"


@dataclass(frozen=True, slots=True)
class PortfolioEvaluation:
    """Distribution-only evaluation of one selected portfolio."""

    strategy: str
    action_ids: tuple[str, ...]
    cost_summary: DistributionSummary
    benefit_summary: DistributionSummary
    net_benefit_summary: DistributionSummary
    residual_ale_summary: DistributionSummary
    baseline_ale_summary: DistributionSummary
    by_scenario_residual: Mapping[str, DistributionSummary]


def cost_samples(
    catalogs: CatalogBundle,
    selected: frozenset[str],
    seed: int,
    n_trials: int,
) -> NDArray[np.float64]:
    """Draw action costs with per-action CRN so portfolios are comparable."""
    if not selected:
        return np.zeros(n_trials, dtype=np.float64)
    bounds = {action.id: action.cost_inr for action in catalogs.actions}
    total = np.zeros(n_trials, dtype=np.float64)
    for action_id in sorted(selected):
        params = bounds[action_id]
        uniforms = generate_uniform_vector(
            get_rng(derive_scenario_seed(seed, f"cost:{action_id}")), n_trials
        )
        total = total + pert(params.min, params.mode, params.max, u=uniforms)
    return total


def _remaining_findings(
    findings: Sequence[FindingCreate],
    model: ActionModel,
    selected: frozenset[str],
) -> list[FindingCreate]:
    """Apply the catalog's declared finding-removal lists to the ingested findings."""
    profile_map = model.by_id()
    removed = {
        finding_id
        for action_id in selected
        for finding_id in profile_map[action_id].removes_findings
    }
    return [finding for finding in findings if finding.id not in removed]


def evaluate_portfolio(
    catalogs: CatalogBundle,
    request: QuantificationRequest,
    baseline: QuantificationResult,
    model: ActionModel,
    strategy: str,
    selected: Sequence[str],
    seed: int,
    cache: ScenarioSampleCache[ScenarioSimulation] | None = None,
) -> PortfolioEvaluation:
    """Re-run the quantifier for a portfolio using the baseline's CRN draws."""
    if request.n_trials != baseline.n_trials or request.seed != baseline.seed:
        raise ValueError("portfolio request must share the baseline seed and trial count")

    selected_set = frozenset(selected)
    scenario_ids = tuple(baseline.by_scenario)
    retention = retention_factors(model, selected_set, scenario_ids)
    max_events = catalogs.priors.simulation.max_annual_events_vectorized
    mitigation = {
        scenario_id: np.full(
            (baseline.n_trials, max_events), factor, dtype=np.float64
        )
        for scenario_id, factor in retention.items()
    }
    mitigated_request = QuantificationRequest(
        catalogs=request.catalogs,
        assets=request.assets,
        findings=_remaining_findings(request.findings, model, selected_set),
        seed=request.seed,
        n_trials=request.n_trials,
        input_provenance=request.input_provenance,
        created_at=request.created_at,
        mitigation_factors=mitigation,
    )
    mitigated = run_quantification(mitigated_request, cache)
    cost = cost_samples(catalogs, selected_set, seed, baseline.n_trials)
    benefit = baseline.annual_losses - mitigated.annual_losses
    net_benefit = benefit - cost

    return PortfolioEvaluation(
        strategy=strategy,
        action_ids=tuple(sorted(selected)),
        cost_summary=summarise_distribution(cost),
        benefit_summary=summarise_distribution(benefit),
        net_benefit_summary=summarise_distribution(net_benefit),
        residual_ale_summary=summarise_distribution(mitigated.annual_losses),
        baseline_ale_summary=summarise_distribution(baseline.annual_losses),
        by_scenario_residual={
            scenario_id: summarise_distribution(values)
            for scenario_id, values in mitigated.by_scenario.items()
        },
    )


def compare_strategies(
    catalogs: CatalogBundle,
    model: ActionModel,
    request: QuantificationRequest,
    baseline: QuantificationResult,
    budget_inr: float,
    effort_limit_hours: float | None = None,
    cache: ScenarioSampleCache[ScenarioSimulation] | None = None,
    include_brute_force: bool = True,
) -> tuple[PortfolioEvaluation, ...]:
    """Solve and evaluate MILP, all baselines and optionally brute force with CRN."""
    seed = request.seed
    portfolios: dict[str, tuple[str, ...]] = {
        BASELINE_STRATEGY: (),
        MILP_STRATEGY: solve_milp(model, budget_inr, effort_limit_hours).selected_actions,
    }
    portfolios.update(
        run_baselines(
            model,
            catalogs,
            request.findings,
            request.assets,
            budget_inr,
            seed,
            effort_limit_hours,
        )
    )
    if include_brute_force:
        portfolios[BRUTE_FORCE_STRATEGY] = brute_force_optimum(
            model, budget_inr, effort_limit_hours
        ).selected_actions

    return tuple(
        evaluate_portfolio(
            catalogs,
            request,
            baseline,
            model,
            strategy,
            selected,
            seed,
            cache,
        )
        for strategy, selected in portfolios.items()
    )
