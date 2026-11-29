"""SIEM event-stream JSON adapter."""

from typing import ClassVar

from app.ingest.base import IngestionResult
from app.ingest.normalise import parse_telemetry_json


class SiemJsonAdapter:
    """Parses observed threat-event counts for Bayesian TEF calibration."""

    source_tool: ClassVar[str] = "siem"

    def parse(self, raw: bytes) -> IngestionResult:
        return parse_telemetry_json(raw, self.source_tool)
