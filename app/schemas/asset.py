"""Canonical asset schemas."""

from pydantic import BaseModel, Field

from app.schemas.common import AssetType


class AssetBase(BaseModel):
    name: str = Field(min_length=1)
    type: AssetType
    business_unit: str = Field(min_length=1)
    criticality: int = Field(ge=1, le=5)
    internet_facing: bool
    records_held: int = Field(ge=0)
    revenue_per_hour_inr: float = Field(ge=0.0)
    downtime_tolerance_hours: float = Field(ge=0.0)
    owner: str = Field(min_length=1)


class AssetCreate(AssetBase):
    """Asset payload including the stable identifier supplied by discovery tools."""

    id: str = Field(min_length=1)


class AssetResponse(AssetCreate):
    """Asset as returned by the API."""
