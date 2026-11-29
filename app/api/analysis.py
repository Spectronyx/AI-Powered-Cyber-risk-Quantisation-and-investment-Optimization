"""Shared analysis helpers for the new API, dashboard, NLQ and scheduler layers.

This module belongs to the API layer: it is the single place where SQLModel rows
are converted into the pure inputs consumed by the quantification and optimisation
cores. The cores themselves remain free of FastAPI and database imports.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
from fastapi import HTTPException
from numpy.typing import NDArray
from sqlmodel import Session, select

from app.api.deps import get_catalog_bundle
from app.config import settings
from app.core.catalogs import CatalogBundle
from app.core.quant import (
    QuantificationRequest,
    QuantificationResult,
    ScenarioSampleCache,
    ScenarioSimulation,
    run_quantification,
)
from app.models.asset import AssetRecord
from app.models.finding import FindingRecord, PostureMetricRecord
from app.schemas.asset import AssetCreate
from app.schemas.common import InputProvenance
from app.schemas.finding import FindingCreate, PostureMetricCreate

ANALYSIS_CACHE: ScenarioSampleCache[ScenarioSimulation] = ScenarioSampleCache(max_entries=128)


@dataclass(frozen=True, slots=True)
class ModelInputs:
    """Canonical model state loaded once per request."""

    assets: tuple[AssetCreate, ...]
    findings: tuple[FindingCreate, ...]
    posture: tuple[PostureMetricCreate, ...]


def load_model_inputs(session: Session) -> ModelInputs:
    """Read canonical assets, findings and posture metrics from SQLite."""
    assets = tuple(
        AssetCreate.model_validate(row.model_dump())
        for row in session.exec(select(AssetRecord))
    )
    findings = tuple(
        FindingCreate.model_validate(row.model_dump())
        for row in session.exec(select(FindingRecord))
    )
    posture = tuple(
        PostureMetricCreate.model_validate(row.model_dump())
        for row in session.exec(select(PostureMetricRecord))
    )
    return ModelInputs(assets=assets, findings=findings, posture=posture)


def require_assets(inputs: ModelInputs) -> None:
    """Reject an unseeded database with an actionable client error."""
    if not inputs.assets:
        raise HTTPException(
            status_code=422,
            detail="No assets in the database; run `make seed` first.",
        )


def make_request(
    catalogs: CatalogBundle,
    assets: Sequence[AssetCreate],
    findings: Sequence[FindingCreate],
    seed: int,
    n_trials: int,
    provenance: InputProvenance,
    created_at: datetime | None = None,
    mitigation_factors: Mapping[str, NDArray[np.float64]] | None = None,
) -> QuantificationRequest:
    """Build a deterministic quantification request with an explicit provenance tag."""
    return QuantificationRequest(
        catalogs=catalogs,
        assets=tuple(assets),
        findings=tuple(findings),
        seed=seed,
        n_trials=n_trials,
        input_provenance=provenance,
        created_at=created_at if created_at is not None else datetime.now(UTC),
        mitigation_factors=mitigation_factors or {},
    )


def run_baseline(
    catalogs: CatalogBundle,
    inputs: ModelInputs,
    seed: int,
    n_trials: int,
    provenance: InputProvenance,
) -> QuantificationResult:
    """Run the FAIR core over the current database state using the shared cache."""
    request = make_request(catalogs, inputs.assets, inputs.findings, seed, n_trials, provenance)
    return run_quantification(request, ANALYSIS_CACHE)


def default_budget(catalogs: CatalogBundle) -> float:
    """Neutral default budget: the mode cost of every catalogued action."""
    return float(sum(action.cost_inr.mode for action in catalogs.actions))


def catalogs_from_dependency() -> CatalogBundle:
    """Return the process-wide catalog bundle for helpers called outside FastAPI DI."""
    return get_catalog_bundle()


def simulation_defaults() -> tuple[int, int]:
    """Return the configured default trial count and master seed."""
    return settings.n_trials, settings.seed
