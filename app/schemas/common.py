"""Canonical enums and reusable contract primitives shared by all schemas."""

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

DEFAULT_ASSUMPTION_WARNING = (
    "Inputs are modelled assumptions. The decision logic is what is being demonstrated. "
    "Monetary values are synthetic/public-prior estimates in INR, not measured losses."
)


class AssetType(StrEnum):
    WEB_APP = "web_app"
    DATABASE = "database"
    ENDPOINT_FLEET = "endpoint_fleet"
    IDENTITY_PROVIDER = "identity_provider"
    CLOUD_WORKLOAD = "cloud_workload"
    NETWORK_DEVICE = "network_device"
    OT_SYSTEM = "ot_system"


class Exposure(StrEnum):
    INTERNET = "internet"
    INTERNAL = "internal"
    ISOLATED = "isolated"


class FindingStatus(StrEnum):
    OPEN = "open"
    REMEDIATED = "remediated"
    ACCEPTED = "accepted"


class FindingType(StrEnum):
    VULNERABILITY = "vulnerability"
    MISCONFIGURATION = "misconfiguration"
    IDENTITY_WEAKNESS = "identity_weakness"
    COVERAGE_GAP = "coverage_gap"


class ThreatType(StrEnum):
    RANSOMWARE = "ransomware"
    DATA_EXFILTRATION = "data_exfiltration"
    ACCOUNT_TAKEOVER = "account_takeover"
    DDOS = "ddos"
    INSIDER_MISUSE = "insider_misuse"
    THIRD_PARTY_COMPROMISE = "third_party_compromise"


class ScenarioMode(StrEnum):
    VULN_DRIVEN = "vuln_driven"
    CONTROL_DRIVEN = "control_driven"


class ActionKind(StrEnum):
    PATCH_BUNDLE = "patch_bundle"
    CONTROL = "control"
    PROCESS = "process"


class PostureMetricName(StrEnum):
    MFA_COVERAGE = "mfa_coverage"
    EDR_COVERAGE = "edr_coverage"
    PATCH_SLA_COMPLIANCE = "patch_sla_compliance"
    BACKUP_TESTED = "backup_tested"
    LOG_COVERAGE = "log_coverage"
    PRIVILEGED_ACCOUNTS_WITHOUT_MFA = "privileged_accounts_without_mfa"
    PUBLIC_BUCKETS = "public_buckets"


class Confidence(StrEnum):
    LOW = "low"
    MED = "med"
    HIGH = "high"


class InputProvenance(StrEnum):
    SYNTHETIC = "synthetic"
    PUBLIC_PRIOR = "public_prior"
    INGESTED = "ingested"


class PERTBounds(BaseModel):
    """Three-point estimate without provenance metadata (used for effects and costs)."""

    model_config = ConfigDict(frozen=True)

    min: float
    mode: float
    max: float

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if not (self.min <= self.mode <= self.max):
            raise ValueError("PERT parameters must satisfy min <= mode <= max")
        return self


class PERTParams(PERTBounds):
    """Three-point estimate carrying the mandatory source and confidence metadata."""

    unit: str | None = None
    source: str = Field(min_length=1)
    confidence: Confidence


class Effectiveness(PERTBounds):
    """Mitigation effectiveness bounded to the probability interval [0, 1]."""

    @model_validator(mode="after")
    def _probability_range(self) -> Self:
        if not (0.0 <= self.min and self.max <= 1.0):
            raise ValueError("effectiveness bounds must lie within [0, 1]")
        return self


class DistributionSummary(BaseModel):
    """The only permitted representation of a monetary output in this project."""

    model_config = ConfigDict(frozen=True)

    mean: float
    p10: float
    p50: float
    p90: float
    p95: float
    p99: float

    @model_validator(mode="after")
    def _ordered_quantiles(self) -> Self:
        values = (self.p10, self.p50, self.p90, self.p95, self.p99)
        if any(later < earlier for earlier, later in zip(values, values[1:], strict=False)):
            raise ValueError("quantiles must be non-decreasing: p10 <= p50 <= p90 <= p95 <= p99")
        return self


class ProvenanceMixin(BaseModel):
    """Embedded in every response that contains monetary values."""

    input_provenance: InputProvenance
    assumption_warning: str = Field(default=DEFAULT_ASSUMPTION_WARNING, min_length=1)
