"""IAM identity-posture JSON adapter."""

from typing import ClassVar

from app.ingest.base import IngestionResult
from app.ingest.normalise import parse_posture_json


class IamPostureAdapter:
    """Parses MFA/privileged-account metrics from IAM exports."""

    source_tool: ClassVar[str] = "iam"

    def parse(self, raw: bytes) -> IngestionResult:
        return parse_posture_json(raw, self.source_tool)
