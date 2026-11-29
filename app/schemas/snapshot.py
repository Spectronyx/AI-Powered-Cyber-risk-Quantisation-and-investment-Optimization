"""Risk-snapshot API contract. All money fields are distribution summaries."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import DistributionSummary, ProvenanceMixin


class LossExceedancePoint(BaseModel):
    loss_inr: float = Field(ge=0.0)
    exceedance_probability: float = Field(ge=0.0, le=1.0)


class RiskSnapshotResponse(ProvenanceMixin):
    id: str = Field(min_length=1)
    created_at: datetime
    run_id: str = Field(min_length=1)
    org_ale_summary: DistributionSummary
    by_unit: dict[str, DistributionSummary]
    by_asset: dict[str, DistributionSummary]
    lec_points: tuple[LossExceedancePoint, ...]
    input_hash: str = Field(min_length=1)
    n_trials: int = Field(ge=1)
    seed: int
