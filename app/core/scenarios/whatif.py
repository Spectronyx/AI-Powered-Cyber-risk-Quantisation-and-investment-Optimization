"""Pure, copy-on-write what-if transformations over canonical model inputs.

No FastAPI, SQLModel or database imports are allowed here. Every transformation
operates on detached Pydantic copies, so a rejected or exploratory scenario can
never mutate persisted inputs. The resulting catalog hash is fingerprinted from
canonical JSON, making repeated transformed runs deterministic.
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.core.catalogs import CatalogBundle
from app.schemas.action import RemediationAction, ScenarioEffect
from app.schemas.asset import AssetCreate
from app.schemas.common import Effectiveness
from app.schemas.finding import FindingCreate
from app.schemas.scenario import ThreatScenario
from app.schemas.whatif import WhatIfTransform

APPLIED_KEYS = (
    "criticality_delta",
    "finding_status",
    "tef_multiplier",
    "action_effect_multiplier",
)


@dataclass(frozen=True, slots=True)
class TransformedState:
    """Detached inputs plus an auditable count of applied edits."""

    catalogs: CatalogBundle
    assets: tuple[AssetCreate, ...]
    findings: tuple[FindingCreate, ...]
    applied: dict[str, int]
    input_hash: str


def _require_known_ids(mapping: Mapping[str, object], known: set[str], label: str) -> None:
    """Fail loudly when a what-if edit references an unknown record identifier."""
    missing = sorted(set(mapping) - known)
    if missing:
        raise ValueError(f"{label} references unknown ids: {missing}")


def _canonical_bytes(payload: object) -> bytes:
    """Serialise a Pydantic dump or mapping to stable, compact JSON bytes."""
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _transformed_hash(
    catalogs: CatalogBundle,
    assets: tuple[AssetCreate, ...],
    findings: tuple[FindingCreate, ...],
    transform: WhatIfTransform,
) -> str:
    """Fingerprint the edited inputs without discarding the base catalog digest."""
    digest = hashlib.sha256()
    digest.update(catalogs.input_hash.encode("utf-8"))
    digest.update(_canonical_bytes(transform.model_dump(mode="json")))
    digest.update(
        _canonical_bytes([asset.model_dump(mode="json") for asset in assets])
    )
    digest.update(
        _canonical_bytes([finding.model_dump(mode="json") for finding in findings])
    )
    digest.update(
        _canonical_bytes(
            [
                scenario.model_dump(mode="json")
                for scenario in sorted(catalogs.scenarios, key=lambda item: item.id)
            ]
        )
    )
    digest.update(
        _canonical_bytes(
            [
                action.model_dump(mode="json")
                for action in sorted(catalogs.actions, key=lambda item: item.id)
            ]
        )
    )
    return digest.hexdigest()


def _transform_assets(
    assets: tuple[AssetCreate, ...],
    deltas: dict[str, int],
) -> tuple[tuple[AssetCreate, ...], int]:
    """Apply criticality deltas to copies and count records that actually changed."""
    _require_known_ids(deltas, {asset.id for asset in assets}, "criticality_delta")
    changed = 0
    result: list[AssetCreate] = []
    for asset in assets:
        delta = deltas.get(asset.id, 0)
        if delta == 0:
            result.append(asset.model_copy(deep=True))
            continue
        revised = asset.criticality + delta
        if not 1 <= revised <= 5:
            raise ValueError(
                f"criticality_delta for '{asset.id}' would produce {revised}; expected 1..5"
            )
        result.append(asset.model_copy(update={"criticality": revised}, deep=True))
        changed += 1
    return tuple(result), changed


def _transform_findings(
    findings: tuple[FindingCreate, ...],
    statuses: dict[str, object],
) -> tuple[tuple[FindingCreate, ...], int]:
    """Apply explicit status overrides to finding copies."""
    _require_known_ids(statuses, {finding.id for finding in findings}, "finding_status")
    changed = 0
    result: list[FindingCreate] = []
    for finding in findings:
        status = statuses.get(finding.id)
        if status is None or finding.status == status:
            result.append(finding.model_copy(deep=True))
            continue
        result.append(finding.model_copy(update={"status": status}, deep=True))
        changed += 1
    return tuple(result), changed


def _transform_scenarios(
    scenarios: tuple[ThreatScenario, ...],
    multipliers: dict[str, float],
) -> tuple[tuple[ThreatScenario, ...], int]:
    """Scale each scenario's PERT threat-event frequency on a detached copy."""
    _require_known_ids(multipliers, {scenario.id for scenario in scenarios}, "tef_multiplier")
    changed = 0
    result: list[ThreatScenario] = []
    for scenario in scenarios:
        multiplier = multipliers.get(scenario.id, 1.0)
        if multiplier == 1.0:
            result.append(scenario.model_copy(deep=True))
            continue
        tef = scenario.tef.model_copy(
            update={
                "min": scenario.tef.min * multiplier,
                "mode": scenario.tef.mode * multiplier,
                "max": scenario.tef.max * multiplier,
            },
            deep=True,
        )
        result.append(scenario.model_copy(update={"tef": tef}, deep=True))
        changed += 1
    return tuple(result), changed


def _transform_effect(effect: ScenarioEffect, multiplier: float) -> ScenarioEffect:
    """Scale one bounded effectiveness estimate, rejecting invalid probability bounds."""
    bounds = Effectiveness(
        min=effect.effectiveness.min * multiplier,
        mode=effect.effectiveness.mode * multiplier,
        max=effect.effectiveness.max * multiplier,
    )
    return effect.model_copy(update={"effectiveness": bounds}, deep=True)


def _transform_actions(
    actions: tuple[RemediationAction, ...],
    multipliers: dict[str, float],
) -> tuple[tuple[RemediationAction, ...], int]:
    """Scale every catalog effect for the named actions on detached copies."""
    _require_known_ids(
        multipliers, {action.id for action in actions}, "action_effect_multiplier"
    )
    changed = 0
    result: list[RemediationAction] = []
    for action in actions:
        multiplier = multipliers.get(action.id, 1.0)
        if multiplier == 1.0:
            result.append(action.model_copy(deep=True))
            continue
        effects = tuple(
            _transform_effect(effect, multiplier) for effect in action.scenario_effects
        )
        result.append(action.model_copy(update={"scenario_effects": effects}, deep=True))
        changed += 1
    return tuple(result), changed


def apply_what_if(
    catalogs: CatalogBundle,
    assets: tuple[AssetCreate, ...] | list[AssetCreate],
    findings: tuple[FindingCreate, ...] | list[FindingCreate],
    transform: WhatIfTransform,
) -> TransformedState:
    """Return a detached, deterministically fingerprinted transformation of model state."""
    asset_tuple = tuple(assets)
    finding_tuple = tuple(findings)

    transformed_assets, asset_changes = _transform_assets(
        asset_tuple, dict(transform.criticality_delta)
    )
    transformed_findings, finding_changes = _transform_findings(
        finding_tuple, dict(transform.finding_status)
    )
    transformed_scenarios, scenario_changes = _transform_scenarios(
        catalogs.scenarios, dict(transform.tef_multiplier)
    )
    transformed_actions, action_changes = _transform_actions(
        catalogs.actions, dict(transform.action_effect_multiplier)
    )

    base_catalogs = CatalogBundle(
        priors=catalogs.priors.model_copy(deep=True),
        scenarios=transformed_scenarios,
        actions=transformed_actions,
        input_hash=catalogs.input_hash,
    )
    applied = {
        "criticality_delta": asset_changes,
        "finding_status": finding_changes,
        "tef_multiplier": scenario_changes,
        "action_effect_multiplier": action_changes,
    }
    input_hash = _transformed_hash(
        base_catalogs, transformed_assets, transformed_findings, transform
    )
    edited_catalogs = CatalogBundle(
        priors=base_catalogs.priors,
        scenarios=base_catalogs.scenarios,
        actions=base_catalogs.actions,
        input_hash=input_hash,
    )
    return TransformedState(
        catalogs=edited_catalogs,
        assets=transformed_assets,
        findings=transformed_findings,
        applied=applied,
        input_hash=input_hash,
    )


def framework_data_dir(data_dir: Path) -> Path:
    """Return the deterministic framework-map directory for a data root."""
    return data_dir / "frameworks"
