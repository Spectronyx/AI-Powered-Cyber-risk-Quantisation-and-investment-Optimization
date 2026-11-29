"""Persistent risk snapshots produced by quantification runs."""

from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


class RiskSnapshotRecord(SQLModel, table=True):
    __tablename__ = "risk_snapshots"

    id: str = Field(primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), index=True)
    run_id: str = Field(index=True)
    org_ale_summary_json: str
    by_unit_json: str
    by_asset_json: str
    lec_points_json: str
    input_hash: str = Field(index=True)
    n_trials: int
    seed: int
