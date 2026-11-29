"""Typed view of ``data/priors.yaml``.

Every numeric assumption in this model is sourced from the YAML file; none is hardcoded
in application code.
"""

from typing import Self

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import Confidence, Exposure, PERTParams, PostureMetricName, ThreatType


class CriticalityMultiplier(BaseModel):
    multiplier: float = Field(ge=0.0)
    source: str = Field(min_length=1)
    confidence: Confidence


class SimulationParams(BaseModel):
    epistemic_sigma_lambda: PERTParams
    systemic_sigma_sys: PERTParams
    max_annual_events_vectorized: int = Field(ge=1)
    default_n_trials: int = Field(ge=1)


class HazardModel(BaseModel):
    kev_floor: PERTParams
    exposure_factors: dict[Exposure, PERTParams]
    asset_internet_facing_uplift: PERTParams
    cvss_to_epss_imputation: dict[str, PERTParams]


class PerRecordCost(BaseModel):
    per_record_min: float = Field(ge=0.0)
    per_record_mode: float = Field(ge=0.0)
    per_record_max: float = Field(ge=0.0)
    unit: str
    source: str = Field(min_length=1)
    confidence: Confidence

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if not (self.per_record_min <= self.per_record_mode <= self.per_record_max):
            raise ValueError("per-record cost must satisfy min <= mode <= max")
        return self


class ReputationLoss(BaseModel):
    p5: float = Field(ge=0.0)
    p95: float = Field(ge=0.0)
    probability_p_secondary: float = Field(ge=0.0, le=1.0)
    unit: str
    source: str = Field(min_length=1)
    confidence: Confidence

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.p95 < self.p5:
            raise ValueError("reputation loss p95 must be >= p5")
        return self


class RegulatoryLoss(BaseModel):
    statutory_cap: float = Field(ge=0.0)
    p5: float = Field(ge=0.0)
    p95: float = Field(ge=0.0)
    probability_p_reg: float = Field(ge=0.0, le=1.0)
    unit: str
    source: str = Field(min_length=1)
    confidence: Confidence

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.p95 < self.p5:
            raise ValueError("regulatory loss p95 must be >= p5")
        if self.p95 > self.statutory_cap:
            raise ValueError("regulatory loss p95 must not exceed the statutory cap")
        return self


class LossMagnitudes(BaseModel):
    incident_response_cost: PERTParams
    recovery_replacement_cost: PERTParams
    legal_and_notification: PerRecordCost
    reputation_damage: ReputationLoss
    regulatory_penalties: RegulatoryLoss
    per_event_loss_cap: float = Field(gt=0.0)


class OptimizationSettings(BaseModel):
    """Modelling choices that govern the portfolio optimiser."""

    overlap_penalty_lambda: PERTParams


class Priors(BaseModel):
    hazard_model: HazardModel
    criticality_multipliers: dict[str, CriticalityMultiplier]
    simulation: SimulationParams
    threat_event_frequencies: dict[ThreatType, PERTParams]
    loss_magnitudes: LossMagnitudes
    optimization: OptimizationSettings
    posture_effectiveness: dict[PostureMetricName, PERTParams]
