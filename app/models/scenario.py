"""Persistent threat-scenario catalogue entries."""

from sqlmodel import Field, SQLModel


class ScenarioRecord(SQLModel, table=True):
    __tablename__ = "scenarios"

    id: str = Field(primary_key=True)
    name: str = Field(index=True)
    mode: str
    payload_json: str
