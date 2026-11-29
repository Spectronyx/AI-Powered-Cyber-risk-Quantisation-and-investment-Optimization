"""Canonical threat-scenario schema."""

from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.common import AssetType, PERTParams, ScenarioMode, ThreatType


class LossComponentName(StrEnum):
    INCIDENT_RESPONSE_COST = "incident_response_cost"
    RECOVERY_REPLACEMENT_COST = "recovery_replacement_cost"
    DOWNTIME_LOSS = "downtime_loss"
    LEGAL_AND_NOTIFICATION = "legal_and_notification"
    REGULATORY_PENALTIES = "regulatory_penalties"
    REPUTATION_DAMAGE = "reputation_damage"


class ThreatScenario(BaseModel):
    id: str = Field(min_length=1)
    name: ThreatType
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    applies_to_asset_types: tuple[AssetType, ...] = Field(min_length=1)
    mode: ScenarioMode
    tef: PERTParams
    loss_components: tuple[LossComponentName, ...] = Field(min_length=1)
    regulatory_applicable: bool
