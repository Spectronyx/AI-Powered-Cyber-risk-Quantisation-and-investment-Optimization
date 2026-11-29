"""Persistent findings and posture observations."""

from datetime import datetime

from sqlmodel import Field, SQLModel


class FindingRecord(SQLModel, table=True):
    __tablename__ = "findings"

    id: str = Field(primary_key=True)
    asset_id: str = Field(index=True)
    source_tool: str = Field(index=True)
    cve_id: str | None = Field(default=None, index=True)
    title: str
    cvss: float | None = None
    epss_30d: float | None = None
    in_kev: bool = False
    exposure: str
    status: str = Field(index=True, default="open")
    first_seen: datetime
    last_seen: datetime
    finding_type: str


class PostureMetricRecord(SQLModel, table=True):
    __tablename__ = "posture_metrics"

    id: str = Field(primary_key=True)
    asset_id: str = Field(index=True)
    metric: str = Field(index=True)
    value: float
    source_tool: str
    observed_at: datetime


class TelemetryObservationRecord(SQLModel, table=True):
    __tablename__ = "telemetry_observations"

    id: str = Field(primary_key=True)
    source_tool: str = Field(index=True)
    threat_type: str = Field(index=True)
    observed_events: int
    timeframe_years: float
