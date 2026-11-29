"""Adapter protocol and row-level error collection for all ingestion sources."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import ClassVar, Protocol

from pydantic import BaseModel

from app.schemas.finding import FindingCreate, PostureMetricCreate


class RowError(BaseModel):
    """A single rejected source row; the rest of the batch continues."""

    source_tool: str
    row_index: int
    reason: str
    raw: str | None = None


@dataclass(frozen=True, slots=True)
class TelemetryObservation:
    """Observed event count used for Gamma-Poisson TEF calibration."""

    threat_type: str
    observed_events: int
    timeframe_years: float


@dataclass(frozen=True, slots=True)
class IngestionResult:
    """Canonical output of any adapter."""

    source_tool: str
    findings: tuple[FindingCreate, ...] = ()
    posture_metrics: tuple[PostureMetricCreate, ...] = ()
    telemetry: tuple[TelemetryObservation, ...] = ()
    errors: tuple[RowError, ...] = ()

    @property
    def accepted_rows(self) -> int:
        """Number of successfully normalised rows."""
        return len(self.findings) + len(self.posture_metrics) + len(self.telemetry)


class Adapter(Protocol):
    """Structural contract implemented by every source adapter."""

    source_tool: ClassVar[str]

    def parse(self, raw: bytes) -> IngestionResult:
        """Parse raw source bytes into canonical records and row errors."""
        ...


def merge_results(results: Sequence[IngestionResult]) -> IngestionResult:
    """Concatenate adapter results without losing per-row error provenance."""
    return IngestionResult(
        source_tool="merged",
        findings=tuple(f for result in results for f in result.findings),
        posture_metrics=tuple(p for result in results for p in result.posture_metrics),
        telemetry=tuple(t for result in results for t in result.telemetry),
        errors=tuple(e for result in results for e in result.errors),
    )
