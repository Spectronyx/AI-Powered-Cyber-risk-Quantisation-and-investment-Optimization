"""Deterministic, non-optimising baseline selection strategies.

Pure module: no FastAPI or database imports. Baselines exist to show what the MILP buys
over naive severity/KEV ranking, benefit-cost greediness and a seeded random portfolio.
"""

from collections.abc import Mapping, Sequence

from app.core.catalogs import CatalogBundle
from app.core.optimize.action_model import ActionModel, is_feasible
from app.core.rng import get_rng
from app.schemas.asset import AssetCreate
from app.schemas.common import FindingStatus
from app.schemas.finding import FindingCreate

BASELINE_STRATEGIES: tuple[str, ...] = (
    "severity_first",
    "kev_first",
    "greedy_ratio",
    "random",
)


def _candidate_assets(
    catalogs: CatalogBundle,
    action_id: str,
    assets: Sequence[AssetCreate],
) -> frozenset[str]:
    """Asset ids reachable by at least one effect of an action."""
    scopes: set[str] = {
        str(effect.asset_scope)
        for action in catalogs.actions
        if action.id == action_id
        for effect in action.scenario_effects
    }
    scenario_types: set[str] = {
        asset_type.value
        for scenario in catalogs.scenarios
        for asset_type in scenario.applies_to_asset_types
    }
    relevant_types = scenario_types if "all" in scopes else scopes & scenario_types
    return frozenset(asset.id for asset in assets if asset.type.value in relevant_types)


def _finding_scores(
    catalogs: CatalogBundle,
    findings: Sequence[FindingCreate],
    assets: Sequence[AssetCreate],
) -> tuple[dict[str, float], dict[str, float]]:
    """Compute severity and KEV exposure scores for every catalog action."""
    open_findings = [f for f in findings if f.status == FindingStatus.OPEN]
    by_asset: dict[str, list[FindingCreate]] = {}
    for finding in open_findings:
        by_asset.setdefault(finding.asset_id, []).append(finding)

    severity: dict[str, float] = {}
    kev: dict[str, float] = {}
    for action in catalogs.actions:
        asset_ids = _candidate_assets(catalogs, action.id, assets)
        relevant = [f for asset_id in asset_ids for f in by_asset.get(asset_id, [])]
        severity[action.id] = max(
            (float(f.cvss) for f in relevant if f.cvss is not None), default=0.0
        )
        kev[action.id] = float(sum(1 for f in relevant if f.in_kev))
    return severity, kev


def _greedy_select(
    model: ActionModel,
    ranked_ids: Sequence[str],
    budget_inr: float,
    effort_limit_hours: float | None,
) -> tuple[str, ...]:
    """Add actions in rank order, retrying dependencies that appear later."""
    selected: set[str] = set()
    pending = list(ranked_ids)
    while pending:
        progressed = False
        for action_id in list(pending):
            candidate = frozenset({*selected, action_id})
            if is_feasible(model, candidate, budget_inr, effort_limit_hours):
                selected.add(action_id)
                pending.remove(action_id)
                progressed = True
        if not progressed:
            break
    return tuple(sorted(selected))


def run_baselines(
    model: ActionModel,
    catalogs: CatalogBundle,
    findings: Sequence[FindingCreate],
    assets: Sequence[AssetCreate],
    budget_inr: float,
    seed: int,
    effort_limit_hours: float | None = None,
) -> dict[str, tuple[str, ...]]:
    """Run all four baselines and return their selected action ids by strategy name."""
    severity, kev = _finding_scores(catalogs, findings, assets)
    profiles = model.by_id()
    ranked_severity = sorted(
        (p.action_id for p in model.profiles), key=lambda aid: (-severity[aid], aid)
    )
    ranked_kev = sorted(
        (p.action_id for p in model.profiles), key=lambda aid: (-kev[aid], -severity[aid], aid)
    )
    ranked_ratio = sorted(
        (p.action_id for p in model.profiles),
        key=lambda aid: (
            -(
                profiles[aid].linear_benefit_inr / profiles[aid].cost_inr
                if profiles[aid].cost_inr > 0.0
                else float("inf")
            ),
            aid,
        ),
    )
    rng = get_rng(seed)
    ranked_random = list(profiles)
    rng.shuffle(ranked_random)

    rankings: Mapping[str, Sequence[str]] = {
        "severity_first": ranked_severity,
        "kev_first": ranked_kev,
        "greedy_ratio": ranked_ratio,
        "random": ranked_random,
    }
    return {
        name: _greedy_select(model, ranking, budget_inr, effort_limit_hours)
        for name, ranking in rankings.items()
    }
