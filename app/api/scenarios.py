"""What-if scenario HTTP endpoints built on the pure transformation core."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from app.api.deps import get_catalog_bundle, get_session
from app.api.scenario_service import run_what_if_analysis
from app.core.catalogs import CatalogBundle
from app.schemas.common import InputProvenance
from app.schemas.whatif import ScenarioCatalogResponse, WhatIfRequest, WhatIfResponse

router = APIRouter(prefix="/api/scenarios", tags=["Scenarios"])


@router.get("/catalog", response_model=ScenarioCatalogResponse, summary="List threat scenarios")
def scenario_catalog(
    catalogs: CatalogBundle = Depends(get_catalog_bundle),
    input_provenance: InputProvenance = Query(default=InputProvenance.SYNTHETIC),
) -> ScenarioCatalogResponse:
    """Expose the scenario catalogue used by the quantifier and what-if engine."""
    return ScenarioCatalogResponse(
        scenarios=tuple(scenario.model_dump(mode="json") for scenario in catalogs.scenarios),
        input_provenance=input_provenance,
    )


@router.post("/what-if", response_model=WhatIfResponse, summary="Re-run with edited inputs")
def what_if(
    payload: WhatIfRequest,
    session: Session = Depends(get_session),
    catalogs: CatalogBundle = Depends(get_catalog_bundle),
) -> WhatIfResponse:
    """Compare baseline and edited models on identical Monte Carlo draws.

    ``portfolio`` is the residual ALE distribution after applying the MILP
    recommendation to the edited model; all monetary fields carry provenance.
    """
    try:
        return run_what_if_analysis(session, catalogs, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
