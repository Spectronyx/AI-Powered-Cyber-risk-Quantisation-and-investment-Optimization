"""Risk-quantification HTTP endpoints."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlmodel import Session, select

from app.api.deps import get_catalog_bundle, get_session
from app.config import settings
from app.core.catalogs import CatalogBundle
from app.core.quant import (
    QuantificationRequest,
    ScenarioSampleCache,
    ScenarioSimulation,
    run_quantification,
)
from app.ingest.persist import upsert_snapshot
from app.schemas.asset import AssetCreate
from app.schemas.common import InputProvenance
from app.schemas.finding import FindingCreate
from app.schemas.snapshot import RiskSnapshotResponse

router = APIRouter(prefix="/api/risk", tags=["Risk"])

_CACHE: ScenarioSampleCache[ScenarioSimulation] = ScenarioSampleCache(max_entries=32)


class RiskRunInfo(BaseModel):
    """Non-monetary metadata about the simulation run."""

    scenarios: int
    cache_hits: int
    cache_misses: int


class RiskSummaryResponse(RiskSnapshotResponse):
    run_info: RiskRunInfo


def _load_inputs(session: Session) -> tuple[list[AssetCreate], list[FindingCreate]]:
    from app.models.asset import AssetRecord
    from app.models.finding import FindingRecord

    assets = [
        AssetCreate.model_validate(row.model_dump()) for row in session.exec(select(AssetRecord))
    ]
    findings = [
        FindingCreate.model_validate(row.model_dump())
        for row in session.exec(select(FindingRecord))
    ]
    return assets, findings


@router.get("/summary", response_model=RiskSummaryResponse, summary="Quantify annual cyber loss")
def risk_summary(
    session: Session = Depends(get_session),
    catalogs: CatalogBundle = Depends(get_catalog_bundle),
    n_trials: int = Query(default=1000, ge=1, le=50_000),
    seed: int = Query(default=settings.seed),
    input_provenance: InputProvenance = Query(default=InputProvenance.SYNTHETIC),
    persist: bool = Query(default=True),
) -> RiskSummaryResponse:
    """Run the FAIR Monte Carlo engine over the current database state.

    Every monetary field is a distribution summary; the response also carries
    ``input_provenance`` and ``assumption_warning``.
    """
    assets, findings = _load_inputs(session)
    if not assets:
        raise HTTPException(
            status_code=422,
            detail="No assets in the database; run `make seed` first.",
        )

    before = _CACHE.stats()
    request = QuantificationRequest(
        catalogs=catalogs,
        assets=assets,
        findings=findings,
        seed=seed,
        n_trials=n_trials,
        input_provenance=input_provenance,
        created_at=datetime.now(UTC),
    )
    result = run_quantification(request, _CACHE)
    after = _CACHE.stats()

    if persist:
        upsert_snapshot(session, result.snapshot)

    return RiskSummaryResponse(
        **result.snapshot.model_dump(),
        run_info=RiskRunInfo(
            scenarios=len(catalogs.scenarios),
            cache_hits=after.hits - before.hits,
            cache_misses=after.misses - before.misses,
        ),
    )
