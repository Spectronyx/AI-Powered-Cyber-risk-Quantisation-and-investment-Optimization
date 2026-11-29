"""CSPM cloud-posture JSON adapter."""

from typing import ClassVar

from app.ingest.base import IngestionResult
from app.ingest.normalise import parse_posture_json


class CspmPostureAdapter:
    """Parses public-bucket, backup and patch posture metrics from CSPM exports."""

    source_tool: ClassVar[str] = "cspm"

    def parse(self, raw: bytes) -> IngestionResult:
        return parse_posture_json(raw, self.source_tool)
