"""Persistent remediation-action catalogue entries."""

from sqlmodel import Field, SQLModel


class ActionRecord(SQLModel, table=True):
    __tablename__ = "actions"

    id: str = Field(primary_key=True)
    name: str = Field(index=True)
    kind: str = Field(index=True)
    payload_json: str
