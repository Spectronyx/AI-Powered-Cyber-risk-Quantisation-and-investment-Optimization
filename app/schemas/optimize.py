"""HTTP contracts for portfolio optimisation; every monetary field is a distribution."""

from pydantic import BaseModel, Field

from app.schemas.common import ActionKind, DistributionSummary, ProvenanceMixin


class ActionEffectSummary(BaseModel):
    """Fractional loss reduction for one scenario."""

    scenario_id: str
    effectiveness: float = Field(ge=0.0, le=1.0)


class ActionOption(BaseModel):
    """A selectable remediation action with its cost distribution."""

    id: str
    name: str
    kind: ActionKind
    cost_summary: DistributionSummary
    effort_hours: int = Field(ge=0)
    effects: tuple[ActionEffectSummary, ...]
    depends_on: tuple[str, ...]
    excludes: tuple[str, ...]


class ActionsResponse(ProvenanceMixin):
    """Catalogued actions available to the optimiser."""

    actions: tuple[ActionOption, ...]


class PortfolioResponse(BaseModel):
    """Distribution-only before/after evaluation of one portfolio."""

    strategy: str
    action_ids: tuple[str, ...]
    cost_summary: DistributionSummary
    benefit_summary: DistributionSummary
    net_benefit_summary: DistributionSummary
    residual_ale_summary: DistributionSummary
    baseline_ale_summary: DistributionSummary
    by_scenario_residual: dict[str, DistributionSummary]


class ExplicitEvaluationResponse(ProvenanceMixin):
    """Provenance-bearing wrapper for an explicit portfolio evaluation."""

    portfolio: PortfolioResponse


class RecommendationResponse(ProvenanceMixin):
    """MILP recommendation for one budget and effort limit."""

    seed: int
    n_trials: int
    budget_inr: float = Field(ge=0.0)
    effort_limit_hours: float | None = Field(default=None, ge=0.0)
    status: str
    solver_message: str
    selected_actions: tuple[str, ...]
    portfolio: PortfolioResponse


class FrontierPointResponse(BaseModel):
    """One budget point on the solved frontier."""

    budget_inr: float = Field(ge=0.0)
    selected_actions: tuple[str, ...]
    status: str
    portfolio: PortfolioResponse
    is_knee: bool
    knee_distance: float = Field(ge=0.0)


class FrontierResponse(ProvenanceMixin):
    """Budget sweep with a geometric knee flag."""

    seed: int
    n_trials: int
    max_budget_inr: float = Field(ge=0.0)
    knee_index: int | None
    points: tuple[FrontierPointResponse, ...]


class CompareResponse(ProvenanceMixin):
    """All strategies evaluated on the same Monte Carlo draws."""

    seed: int
    n_trials: int
    budget_inr: float = Field(ge=0.0)
    strategies: tuple[PortfolioResponse, ...]
    best_strategy_by_mean_net_benefit: str


class PortfolioEvaluationRequest(BaseModel):
    """Explicit action list for deterministic what-if evaluation."""

    action_ids: tuple[str, ...] = ()
    budget_inr: float = Field(default=0.0, ge=0.0)
    n_trials: int = Field(default=1000, ge=1, le=50_000)
    seed: int = 42
    effort_limit_hours: float | None = Field(default=None, ge=0.0)
