"""Pure action-effect model used by every portfolio optimiser.

The model converts catalog effectiveness ranges, observed posture and asset scope into a
per-scenario fractional loss reduction. Money enters only as a baseline expected annual
loss supplied by the quantification core; no monetary result is emitted from this module.
"""

import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.core.catalogs import CatalogBundle
from app.core.quant.engine import QuantificationResult
from app.ingest.posture import PostureEffect, posture_to_effectiveness
from app.schemas.action import RemediationAction
from app.schemas.asset import AssetCreate
from app.schemas.common import AssetType
from app.schemas.finding import FindingCreate, PostureMetricCreate
from app.schemas.scenario import ThreatScenario


@dataclass(frozen=True, slots=True)
class ActionProfile:
    """A single remediation action reduced to optimiser-facing coefficients."""

    action_id: str
    name: str
    cost_inr: float
    effort_hours: int
    effects: Mapping[str, float]
    depends_on: tuple[str, ...]
    excludes: tuple[str, ...]
    removes_findings: frozenset[str]
    linear_benefit_inr: float

    def effect_on(self, scenario_id: str) -> float:
        """Return the modelled fractional loss reduction for one scenario."""
        return float(self.effects.get(scenario_id, 0.0))


@dataclass(frozen=True, slots=True)
class ActionModel:
    """All validated action profiles plus shared scenario baseline means."""

    profiles: tuple[ActionProfile, ...]
    baseline_eal_inr: Mapping[str, float]
    lambda_overlap: float

    def by_id(self) -> dict[str, ActionProfile]:
        """Index profiles by their stable catalog identifier."""
        return {profile.action_id: profile for profile in self.profiles}

    def effects_matrix(self, scenario_ids: Sequence[str]) -> dict[str, tuple[float, ...]]:
        """Return one effectiveness vector per scenario, aligned with ``profiles``."""
        return {
            scenario_id: tuple(
                profile.effect_on(scenario_id) for profile in self.profiles
            )
            for scenario_id in scenario_ids
        }


def _scenario_assets(
    scenario: ThreatScenario,
    assets: Sequence[AssetCreate],
) -> tuple[AssetCreate, ...]:
    """Assets that the scenario can affect, in stable catalog order."""
    return tuple(asset for asset in assets if asset.type in scenario.applies_to_asset_types)


def _criticality_total(assets: Sequence[AssetCreate], catalogs: CatalogBundle) -> float:
    """Sum sourced criticality multipliers over a set of assets."""
    return float(
        sum(
            catalogs.priors.criticality_multipliers[f"crit_{asset.criticality}"].multiplier
            for asset in assets
        )
    )


def _asset_scope_share(
    effect_scope: AssetType | str,
    scenario: ThreatScenario,
    assets: Sequence[AssetCreate],
    catalogs: CatalogBundle,
) -> float:
    """Fraction of scenario loss reachable by an action scoped to one asset type.

    Allocating by sourced criticality multiplier (rather than a raw asset count) keeps a
    crown-jewel asset from being treated as equivalent to a low-impact endpoint.
    """
    scenario_assets = _scenario_assets(scenario, assets)
    if not scenario_assets:
        return 0.0
    if effect_scope == "all":
        return 1.0
    scoped = tuple(asset for asset in scenario_assets if asset.type == effect_scope)
    if not scoped:
        return 0.0
    denominator = _criticality_total(scenario_assets, catalogs)
    if denominator <= 0.0:
        return 0.0
    return min(1.0, max(0.0, _criticality_total(scoped, catalogs) / denominator))


def _posture_modifiers(
    posture_metrics: Sequence[PostureMetricCreate],
    actions: Sequence[RemediationAction],
    catalogs: CatalogBundle,
) -> dict[tuple[str, str], float]:
    """Map (action_id, threat_type) to the weakest relevant posture factor."""
    effects: tuple[PostureEffect, ...] = posture_to_effectiveness(
        posture_metrics, actions, catalogs.priors
    )
    return {
        (effect.action_id, effect.threat_type.value): float(effect.modifier)
        for effect in effects
    }


def _targeted_scenarios(
    action_id: str,
    effect_scenario_id: str | None,
    effect_threat_type: str | None,
    scenarios: Sequence[ThreatScenario],
) -> tuple[ThreatScenario, ...]:
    """Resolve a catalog effect to concrete scenario ids without embedded assumptions."""
    if effect_scenario_id is not None:
        matched = tuple(s for s in scenarios if s.id == effect_scenario_id)
        if not matched:
            raise ValueError(f"{action_id}: unknown scenario_id '{effect_scenario_id}'")
        return matched
    if effect_threat_type is not None:
        return tuple(s for s in scenarios if s.name.value == effect_threat_type)
    raise ValueError(f"{action_id}: scenario effect has neither scenario_id nor threat_type")


def build_action_model(
    catalogs: CatalogBundle,
    baseline: QuantificationResult,
    assets: Sequence[AssetCreate],
    findings: Sequence[FindingCreate],
    posture_metrics: Sequence[PostureMetricCreate],
) -> ActionModel:
    """Derive optimiser coefficients from catalogs, observed posture and baseline EAL."""
    scenario_ids = tuple(scenario.id for scenario in catalogs.scenarios)
    unknown_baselines = set(scenario_ids) - set(baseline.by_scenario)
    if unknown_baselines:
        raise ValueError(f"baseline is missing scenarios: {sorted(unknown_baselines)}")

    baseline_eal = {
        scenario_id: float(summary.mean)
        for scenario_id, summary in baseline.scenario_summaries.items()
        if scenario_id in scenario_ids
    }
    posture = _posture_modifiers(posture_metrics, catalogs.actions, catalogs)
    known_ids = {action.id for action in catalogs.actions}
    known_findings = {finding.id for finding in findings}
    profiles: list[ActionProfile] = []

    for action in catalogs.actions:
        missing = sorted(set(action.depends_on + action.excludes) - known_ids)
        if missing:
            raise ValueError(f"{action.id}: unknown related actions {missing}")
        missing_findings = sorted(set(action.removes_findings) - known_findings)
        if missing_findings:
            raise ValueError(f"{action.id}: unknown findings {missing_findings}")

        effects: dict[str, float] = {}
        for effect in action.scenario_effects:
            modifier = (
                posture.get((action.id, effect.threat_type.value), 1.0)
                if effect.threat_type is not None
                else 1.0
            )
            for scenario in _targeted_scenarios(
                action.id, effect.scenario_id, effect.threat_type, catalogs.scenarios
            ):
                share = _asset_scope_share(
                    effect.asset_scope, scenario, assets, catalogs
                )
                effective = float(effect.effectiveness.mode) * modifier * share
                effective = min(1.0, max(0.0, effective))
                effects[scenario.id] = max(effects.get(scenario.id, 0.0), effective)

        linear_benefit = float(
            sum(baseline_eal.get(sid, 0.0) * value for sid, value in effects.items())
        )
        profiles.append(
            ActionProfile(
                action_id=action.id,
                name=action.name,
                cost_inr=float(action.cost_inr.mode),
                effort_hours=int(action.effort_hours),
                effects=effects,
                depends_on=action.depends_on,
                excludes=action.excludes,
                removes_findings=frozenset(action.removes_findings),
                linear_benefit_inr=linear_benefit,
            )
        )

    return ActionModel(
        profiles=tuple(profiles),
        baseline_eal_inr=baseline_eal,
        lambda_overlap=float(catalogs.priors.optimization.overlap_penalty_lambda.mode),
    )


def is_feasible(
    model: ActionModel,
    selected: frozenset[str],
    budget_inr: float,
    effort_limit_hours: float | None = None,
) -> bool:
    """Check budget, effort, dependency and exclusion feasibility of a selection."""
    if budget_inr < 0.0:
        raise ValueError("budget_inr must be non-negative")
    profiles = model.by_id()
    unknown = sorted(selected - set(profiles))
    if unknown:
        raise ValueError(f"unknown action ids: {unknown}")
    chosen = [profiles[action_id] for action_id in sorted(selected)]
    total_cost = sum(profile.cost_inr for profile in chosen)
    if total_cost > budget_inr and not math.isclose(
        total_cost,
        budget_inr,
        rel_tol=sys.float_info.epsilon,
        abs_tol=0.0,
    ):
        return False
    if effort_limit_hours is not None and sum(p.effort_hours for p in chosen) > effort_limit_hours:
        return False
    for profile in chosen:
        if any(dependency not in selected for dependency in profile.depends_on):
            return False
        if any(excluded in selected for excluded in profile.excludes):
            return False
    return True


def retention_factors(
    model: ActionModel,
    selected: frozenset[str],
    scenario_ids: Sequence[str],
) -> dict[str, float]:
    """Combine selected action effects multiplicatively into loss retention factors.

    A retention factor of ``r`` means the portfolio leaves fraction ``r`` of the baseline
    loss in a scenario; the fractional benefit is therefore ``1 - r``.
    """
    profiles = model.by_id()
    return {
        scenario_id: float(
            math.prod(
                1.0 - profiles[action_id].effect_on(scenario_id)
                for action_id in sorted(selected)
            )
        )
        for scenario_id in scenario_ids
    }
