"""HTTP contracts for the asset inventory dashboard."""

from pydantic import Field

from app.schemas.asset import AssetResponse
from app.schemas.common import ProvenanceMixin


class AssetInventoryResponse(ProvenanceMixin):
    """Asset inventory used by the dashboard.

    ``revenue_per_hour_inr`` is an ingested input, not a monetary output; the
    provenance fields are still present because the payload contains rupee values.
    """

    assets: tuple[AssetResponse, ...]
    total_assets: int = Field(ge=0)
    business_units: tuple[str, ...]
