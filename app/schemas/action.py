"""Canonical remediation-action schema."""

from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ActionKind, AssetType, Effectiveness, PERTBounds, ThreatType


class ScenarioEffect(BaseModel):
    """A mitigation's effect on one threat type/scenario, scoped to asset types or all."""

    scenario_id: str | None = None
    threat_type: ThreatType | None = None
    asset_scope: AssetType | Literal["all"] = "all"
    effectiveness: Effectiveness

    @model_validator(mode="after")
    def _has_target(self) -> Self:
        if self.scenario_id is None and self.threat_type is None:
            raise ValueError("scenario_effect requires scenario_id or threat_type")
        return self


class RemediationAction(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    kind: ActionKind
    cost_inr: PERTBounds
    effort_hours: int = Field(ge=0)
    removes_findings: tuple[str, ...] = ()
    scenario_effects: tuple[ScenarioEffect, ...] = Field(min_length=1)
    depends_on: tuple[str, ...] = ()
    excludes: tuple[str, ...] = ()
    framework_controls: tuple[str, ...] = ()
