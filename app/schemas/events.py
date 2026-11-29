"""Server-sent event contracts for continuous re-quantification updates."""

from datetime import datetime

from pydantic import Field

from app.schemas.common import DistributionSummary, ProvenanceMixin


class RiskUpdateEvent(ProvenanceMixin):
    """One live snapshot announcement broadcast to dashboard subscribers."""

    event: str = Field(default="risk_snapshot", min_length=1)
    generated_at: datetime
    run_id: str = Field(min_length=1)
    input_hash: str = Field(min_length=1)
    org_ale_summary: DistributionSummary
