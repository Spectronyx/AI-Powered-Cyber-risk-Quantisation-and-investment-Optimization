"""Orchestration of a complete FAIR-style quantification run.

Pure module: no FastAPI, SQLModel or database imports. Given the same catalogs,
inputs, seed and trial count, this function returns identical outputs.
"""

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

import numpy as np
from numpy.typing import NDArray

from app.core.catalogs import CatalogBundle
from app.core.quant.aggregate import (
    allocate_scenario_losses,
    loss_exceedance_curve,
    rollup_by_unit,
    summarise_distribution,
)
from app.core.quant.cache import ScenarioSampleCache
from app.core.quant.scenario_sim import (
    ScenarioSimulation,
    make_simulation_draws,
    simulate_scenario,
    vulnerability_pressure,
)
from app.schemas.asset import AssetCreate
from app.schemas.common import DistributionSummary, InputProvenance
from app.schemas.finding import FindingCreate
from app.schemas.scenario import ThreatScenario
from app.schemas.snapshot import RiskSnapshotResponse

DETERMINISTIC_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class QuantificationRequest:
    """All external inputs to a quantification run."""

    catalogs: CatalogBundle
    assets: Sequence[AssetCreate]
    findings: Sequence[FindingCreate]
    seed: int
    n_trials: int
    input_provenance: InputProvenance = InputProvenance.SYNTHETIC
    created_at: datetime = DETERMINISTIC_EPOCH
    mitigation_factors: Mapping[str, NDArray[np.float64]] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class QuantificationResult:
    """Distributions plus the raw trial arrays needed by the optimisation core."""

    snapshot: RiskSnapshotResponse
    annual_losses: NDArray[np.float64]
    by_scenario: Mapping[str, NDArray[np.float64]]
    by_unit: Mapping[str, NDArray[np.float64]]
    by_asset: Mapping[str, NDArray[np.float64]]
    scenario_summaries: Mapping[str, DistributionSummary]
    input_hash: str
    seed: int
    n_trials: int


def _data_hash(
    catalog_hash: str,
    assets: Sequence[AssetCreate],
    findings: Sequence[FindingCreate],
) -> str:
    """Hash catalogue assumptions and every contributing input record."""
    digest = hashlib.sha256()
    digest.update(catalog_hash.encode("utf-8"))
    for asset in sorted(assets, key=lambda item: item.id):
        digest.update(f"A:{asset.id}:{asset.type}:{asset.criticality}".encode())
        digest.update(b"\0")
    for finding in sorted(findings, key=lambda item: item.id):
        digest.update(
            f"F:{finding.id}:{finding.status}:{finding.exposure}:{finding.cve_id}".encode()
        )
        digest.update(b"\0")
    return digest.hexdigest()


def _mitigation_variant(factors: Mapping[str, NDArray[np.float64]]) -> str:
    """Fingerprint mitigation factors so different portfolios never share a cache key."""
    if not factors:
        return "baseline"
    digest = hashlib.sha256()
    for scenario_id in sorted(factors):
        digest.update(scenario_id.encode("utf-8"))
        digest.update(np.asarray(factors[scenario_id], dtype=np.float64).tobytes())
    return f"mitigated-{digest.hexdigest()[:12]}"


def _criticality_multiplier(
    assets: Sequence[AssetCreate],
    catalogs: CatalogBundle,
) -> float:
    """Mean sourced multiplier across the assets a scenario can affect."""
    if not assets:
        return 0.0
    values = [
        catalogs.priors.criticality_multipliers[f"crit_{asset.criticality}"].multiplier
        for asset in assets
    ]
    return float(np.mean(values))


def _exposure_weights(
    scenario_assets: Sequence[AssetCreate],
    findings_by_asset: Mapping[str, list[FindingCreate]],
    catalogs: CatalogBundle,
    vuln_driven: bool,
) -> dict[str, float]:
    """Allocation weights: sourced criticality × scenario-specific finding pressure."""
    weights: dict[str, float] = {}
    for asset in scenario_assets:
        multiplier = catalogs.priors.criticality_multipliers[
            f"crit_{asset.criticality}"
        ].multiplier
        pressure = (
            vulnerability_pressure(findings_by_asset.get(asset.id, []), catalogs.priors)
            if vuln_driven
            else 0.0
        )
        weights[asset.id] = float(multiplier * (1.0 + pressure))
    return weights


def run_quantification(
    request: QuantificationRequest,
    cache: ScenarioSampleCache[ScenarioSimulation] | None = None,
) -> QuantificationResult:
    """Run every catalog scenario, roll up distributions and build a risk snapshot."""
    if request.n_trials < 1:
        raise ValueError("n_trials must be at least 1")

    catalogs = request.catalogs
    priors = catalogs.priors
    input_hash = _data_hash(catalogs.input_hash, request.assets, request.findings)
    scenario_ids = [scenario.id for scenario in catalogs.scenarios]

    draws = make_simulation_draws(
        scenario_ids,
        (request.n_trials, priors.simulation.max_annual_events_vectorized),
        priors.simulation.systemic_sigma_sys.mode,
        request.seed,
        request.n_trials,
    )

    findings_by_asset: dict[str, list[FindingCreate]] = {}
    for finding in request.findings:
        findings_by_asset.setdefault(finding.asset_id, []).append(finding)

    scenario_losses: dict[str, NDArray[np.float64]] = {}
    scenario_summaries: dict[str, DistributionSummary] = {}
    weights: dict[str, dict[str, float]] = {}
    asset_units: dict[str, str] = {}

    for scenario in catalogs.scenarios:
        applicable = [a for a in request.assets if a.type in scenario.applies_to_asset_types]
        relevant_findings = [
            f for f in request.findings if f.asset_id in {a.id for a in applicable}
        ]
        variant = _mitigation_variant(request.mitigation_factors)
        key = ScenarioSampleCache.build_key(
            input_hash, scenario.id, request.seed, request.n_trials, variant
        )

        def producer(
            bound_scenario: ThreatScenario = scenario,
            bound_findings: Sequence[FindingCreate] = relevant_findings,
            bound_assets: Sequence[AssetCreate] = applicable,
            bound_id: str = scenario.id,
        ) -> ScenarioSimulation:
            return simulate_scenario(
                bound_scenario,
                findings=bound_findings,
                priors=priors,
                draws=draws,
                seed=request.seed,
                n_trials=request.n_trials,
                records_held=sum(asset.records_held for asset in bound_assets),
                criticality_multiplier=_criticality_multiplier(bound_assets, catalogs),
                mitigation_factor=request.mitigation_factors.get(bound_id),
            )

        simulation = cache.get_or_compute(key, producer) if cache else producer()
        scenario_losses[scenario.id] = simulation.annual_losses
        scenario_summaries[scenario.id] = summarise_distribution(simulation.annual_losses)
        weights[scenario.id] = _exposure_weights(
            applicable,
            findings_by_asset,
            catalogs,
            scenario.mode.value == "vuln_driven",
        )
        for asset in applicable:
            asset_units[asset.id] = asset.business_unit

    total_losses = np.sum(list(scenario_losses.values()), axis=0)
    asset_losses = allocate_scenario_losses(
        scenario_losses, weights, list(asset_units)
    )
    unit_losses = rollup_by_unit(asset_losses, asset_units)

    run_id = f"run-{input_hash[:12]}-{request.seed}-{request.n_trials}"
    snapshot = RiskSnapshotResponse(
        id=f"snap-{input_hash[:12]}-{request.seed}",
        created_at=request.created_at,
        run_id=run_id,
        org_ale_summary=summarise_distribution(total_losses),
        by_unit={
            unit: summarise_distribution(values) for unit, values in unit_losses.items()
        },
        by_asset={
            asset_id: summarise_distribution(values)
            for asset_id, values in asset_losses.items()
        },
        lec_points=loss_exceedance_curve(total_losses),
        input_hash=input_hash,
        n_trials=request.n_trials,
        seed=request.seed,
        input_provenance=request.input_provenance,
    )

    return QuantificationResult(
        snapshot=snapshot,
        annual_losses=total_losses,
        by_scenario=scenario_losses,
        by_unit=unit_losses,
        by_asset=asset_losses,
        scenario_summaries=scenario_summaries,
        input_hash=input_hash,
        seed=request.seed,
        n_trials=request.n_trials,
    )
