"""Qualys/Nessus-style vulnerability scanner CSV adapter."""

import csv
import io
from typing import ClassVar

from app.ingest.base import IngestionResult, RowError
from app.ingest.normalise import normalise_finding

REQUIRED_COLUMNS = frozenset(
    {
        "Finding_ID",
        "Asset_ID",
        "Finding_Title",
        "CVE",
        "CVSS_Score",
        "EPSS_Score",
        "In_KEV",
        "Exposure",
        "Status",
        "Finding_Type",
        "First_Seen",
        "Last_Seen",
    }
)


class ScannerCsvAdapter:
    """Parses a documented CSV export; bad rows are reported, not silently dropped."""

    source_tool: ClassVar[str] = "scanner"

    def parse(self, raw: bytes) -> IngestionResult:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        if reader.fieldnames is None:
            raise ValueError("scanner CSV has no header row")
        missing = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing:
            raise ValueError(f"scanner CSV missing columns: {', '.join(sorted(missing))}")

        findings = []
        errors: list[RowError] = []
        for index, row in enumerate(reader, start=1):
            try:
                findings.append(normalise_finding(row, self.source_tool, index))
            except (ValueError, TypeError) as exc:
                errors.append(
                    RowError(
                        source_tool=self.source_tool,
                        row_index=index,
                        reason=str(exc),
                        raw=str(row),
                    )
                )
        return IngestionResult(
            source_tool=self.source_tool,
            findings=tuple(findings),
            errors=tuple(errors),
        )
