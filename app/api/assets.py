"""Asset inventory endpoint used by the dashboard and NLQ tool layer."""

from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.api.analysis import load_model_inputs
from app.api.deps import get_session
from app.schemas.asset import AssetResponse
from app.schemas.assets import AssetInventoryResponse
from app.schemas.common import InputProvenance

router = APIRouter(prefix="/api/assets", tags=["Assets"])


@router.get("", response_model=AssetInventoryResponse, summary="List canonical assets")
def list_assets(
    session: Session = Depends(get_session),
    input_provenance: InputProvenance = InputProvenance.SYNTHETIC,
) -> AssetInventoryResponse:
    """Return the asset inventory with provenance metadata."""
    inputs = load_model_inputs(session)
    return AssetInventoryResponse(
        assets=tuple(AssetResponse.model_validate(asset.model_dump()) for asset in inputs.assets),
        total_assets=len(inputs.assets),
        business_units=tuple(sorted({asset.business_unit for asset in inputs.assets})),
        input_provenance=input_provenance,
    )
