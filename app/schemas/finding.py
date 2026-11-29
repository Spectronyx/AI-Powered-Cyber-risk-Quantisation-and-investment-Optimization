"""Canonical finding and posture-metric schemas."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import Exposure, FindingStatus, FindingType, PostureMetricName


class FindingBase(BaseModel):
    asset_id: str = Field(min_length=1)
    source_tool: str = Field(min_length=1)
    cve_id: str | None = None
    title: str = Field(min_length=1)
    cvss: float | None = Field(default=None, ge=0.0, le=10.0)
    epss_30d: float | None = Field(default=None, ge=0.0, le=1.0)
    in_kev: bool = False
    exposure: Exposure
    status: FindingStatus = FindingStatus.OPEN
    first_seen: datetime
    last_seen: datetime
    finding_type: FindingType = FindingType.VULNERABILITY


class FindingCreate(FindingBase):
    """Normalised finding produced by an ingestion adapter."""

    id: str = Field(min_length=1)


class FindingResponse(FindingBase):
    id: str = Field(min_length=1)


class PostureMetricBase(BaseModel):
    asset_id: str = Field(min_length=1)
    metric: PostureMetricName
    value: float
    source_tool: str = Field(min_length=1)
    observed_at: datetime


class PostureMetricCreate(PostureMetricBase):
    """Normalised posture observation from IAM/EDR/CSPM feeds."""

    id: str = Field(min_length=1)


class PostureMetricResponse(PostureMetricBase):
    id: str = Field(min_length=1)
