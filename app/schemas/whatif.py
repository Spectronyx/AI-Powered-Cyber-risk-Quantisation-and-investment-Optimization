"""Contracts for deterministic what-if transformations of the model inputs."""

from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.common import (
    DistributionSummary,
    FindingStatus,
    InputProvenance,
    ProvenanceMixin,
)

CriticalityDelta = Annotated[int, Field(ge=-4, le=4)]
PositiveMultiplier = Annotated[float, Field(gt=0.0, le=10.0)]


class WhatIfTransform(BaseModel):
    """Input edits applied to a deep copy of the current model state."""

    name: str = Field(default="untitled", min_length=1)
    criticality_delta: dict[str, CriticalityDelta] = Field(default_factory=dict)
    finding_status: dict[str, FindingStatus] = Field(default_factory=dict)
    tef_multiplier: dict[str, PositiveMultiplier] = Field(default_factory=dict)
    action_effect_multiplier: dict[str, PositiveMultiplier] = Field(default_factory=dict)


class WhatIfRequest(WhatIfTransform):
    """HTTP request carrying transformations and simulation parameters."""

    n_trials: int = Field(default=1000, ge=1, le=50_000)
    seed: int = 42
    budget_inr: float = Field(ge=0.0)
    input_provenance: InputProvenance = InputProvenance.SYNTHETIC


class WhatIfResponse(ProvenanceMixin):
    """Distribution-only before/after view of a what-if transformation.

    ``portfolio`` is the residual annual-loss distribution after applying the
    MILP-recommended actions to the transformed state; cost and benefit are
    reported separately so no monetary field is ever a bare point estimate.
    """

    name: str
    seed: int
    n_trials: int
    budget_inr: float = Field(ge=0.0)
    applied: dict[str, int]
    transformed_input_hash: str = Field(min_length=1)
    baseline_ale_summary: DistributionSummary
    scenario_ale_summary: DistributionSummary
    delta_ale_summary: DistributionSummary
    by_scenario_delta: dict[str, DistributionSummary]
    recommended_actions: tuple[str, ...]
    portfolio: DistributionSummary
    portfolio_cost_summary: DistributionSummary
    portfolio_benefit_summary: DistributionSummary


class ScenarioCatalogResponse(ProvenanceMixin):
    """Threat scenarios available to scenario what-if analysis."""

    scenarios: tuple[dict[str, object], ...]
