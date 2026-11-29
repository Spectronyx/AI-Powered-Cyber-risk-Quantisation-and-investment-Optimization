"""Persistent asset records."""

from sqlmodel import Field, SQLModel


class AssetRecord(SQLModel, table=True):
    __tablename__ = "assets"

    id: str = Field(primary_key=True)
    name: str = Field(index=True)
    type: str = Field(index=True)
    business_unit: str = Field(index=True)
    criticality: int
    internet_facing: bool
    records_held: int
    revenue_per_hour_inr: float
    downtime_tolerance_hours: float
    owner: str
