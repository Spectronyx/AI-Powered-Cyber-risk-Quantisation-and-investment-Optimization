"""Pure row-level normalisation shared by all ingestion adapters."""

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from app.ingest.base import IngestionResult, RowError, TelemetryObservation
from app.schemas.common import Exposure, FindingStatus, FindingType, PostureMetricName, ThreatType
from app.schemas.finding import FindingCreate, PostureMetricCreate


def parse_bool(value: Any) -> bool:
    """Parse common boolean spellings from CSV/JSON feeds."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"true", "t", "yes", "y", "1"}:
        return True
    if text in {"false", "f", "no", "n", "0", ""}:
        return False
    raise ValueError(f"invalid boolean: {value!r}")


def parse_float(value: Any, field: str) -> float:
    """Parse a required finite float."""
    if value is None or str(value).strip() == "":
        raise ValueError(f"{field} is required")
    try:
        parsed = float(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"{field} must be numeric: {value!r}") from exc
    if parsed != parsed or parsed in (float("inf"), float("-inf")):
        raise ValueError(f"{field} must be finite")
    return parsed


def parse_optional_float(value: Any, field: str) -> float | None:
    """Parse an optional float; blank/missing values become None."""
    if value is None or str(value).strip() == "":
        return None
    return parse_float(value, field)


def parse_int(value: Any, field: str) -> int:
    """Parse a required integer."""
    parsed = parse_float(value, field)
    if not parsed.is_integer():
        raise ValueError(f"{field} must be an integer")
    return int(parsed)


def parse_datetime(value: Any, field: str) -> datetime:
    """Parse date-only or ISO-8601 timestamps into timezone-aware UTC."""
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{field} is not a valid ISO date: {value!r}") from exc
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _field(row: Mapping[str, Any], key: str) -> Any:
    return row.get(key)


def _optional_cve(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().upper()
    return text if text and text not in {"N/A", "NONE", "NULL"} else None


def normalise_finding(
    row: Mapping[str, Any],
    source_tool: str,
    row_index: int,
) -> FindingCreate:
    """Map one raw scanner row to a canonical Finding, raising ValueError on bad data."""
    finding_id = str(_field(row, "Finding_ID") or f"{source_tool}-{row_index:05d}").strip()
    asset_id = str(_field(row, "Asset_ID") or "").strip()
    if not asset_id:
        raise ValueError("Asset_ID is required")
    title = str(_field(row, "Finding_Title") or "").strip()
    if not title:
        raise ValueError("Finding_Title is required")

    exposure_raw = str(_field(row, "Exposure") or "internal").strip().lower()
    status_raw = str(_field(row, "Status") or FindingStatus.OPEN.value).strip().lower()
    type_raw = str(_field(row, "Finding_Type") or FindingType.VULNERABILITY.value).strip().lower()

    return FindingCreate(
        id=finding_id,
        asset_id=asset_id,
        source_tool=str(_field(row, "Source_Tool") or source_tool).strip(),
        cve_id=_optional_cve(_field(row, "CVE")),
        title=title,
        cvss=parse_optional_float(_field(row, "CVSS_Score"), "CVSS_Score"),
        epss_30d=parse_optional_float(_field(row, "EPSS_Score"), "EPSS_Score"),
        in_kev=parse_bool(_field(row, "In_KEV") or False),
        exposure=Exposure(exposure_raw),
        status=FindingStatus(status_raw),
        first_seen=parse_datetime(_field(row, "First_Seen"), "First_Seen"),
        last_seen=parse_datetime(_field(row, "Last_Seen"), "Last_Seen"),
        finding_type=FindingType(type_raw),
    )


def normalise_posture_metric(
    row: Mapping[str, Any],
    source_tool: str,
    row_index: int,
) -> PostureMetricCreate:
    """Map one raw posture row to a canonical PostureMetric."""
    asset_id = str(_field(row, "asset_id") or "").strip()
    if not asset_id:
        raise ValueError("asset_id is required")
    metric_raw = str(_field(row, "metric") or "").strip()
    if not metric_raw:
        raise ValueError("metric is required")

    return PostureMetricCreate(
        id=str(_field(row, "id") or f"{source_tool}-pm-{row_index:05d}").strip(),
        asset_id=asset_id,
        metric=PostureMetricName(metric_raw),
        value=parse_float(_field(row, "value"), "value"),
        source_tool=str(_field(row, "source_tool") or source_tool).strip(),
        observed_at=parse_datetime(_field(row, "observed_at"), "observed_at"),
    )


def parse_posture_json(
    raw: bytes,
    source_tool: str,
) -> IngestionResult:
    """Parse a ``{"metrics": [...]}`` posture feed with row-level error collection."""
    payload: Any = json.loads(raw.decode("utf-8-sig"))
    rows = payload.get("metrics") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ValueError(f"{source_tool}: expected a 'metrics' array")

    metrics: list[PostureMetricCreate] = []
    errors: list[RowError] = []
    for index, row in enumerate(rows):
        try:
            if not isinstance(row, Mapping):
                raise ValueError("row must be a JSON object")
            metrics.append(normalise_posture_metric(row, source_tool, index))
        except (ValueError, TypeError) as exc:
            errors.append(
                RowError(
                    source_tool=source_tool,
                    row_index=index,
                    reason=str(exc),
                    raw=json.dumps(row, default=str) if isinstance(row, Mapping) else str(row),
                )
            )
    return IngestionResult(
        source_tool=source_tool,
        posture_metrics=tuple(metrics),
        errors=tuple(errors),
    )


def parse_telemetry_json(raw: bytes, source_tool: str) -> IngestionResult:
    """Parse SIEM ``{"events": [...]}`` JSON into telemetry observations."""
    payload: Any = json.loads(raw.decode("utf-8-sig"))
    rows = payload.get("events") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ValueError(f"{source_tool}: expected an 'events' array")

    observations: list[TelemetryObservation] = []
    errors: list[RowError] = []
    for index, row in enumerate(rows):
        try:
            if not isinstance(row, Mapping):
                raise ValueError("row must be a JSON object")
            threat = ThreatType(str(row.get("threat_type", "")).strip())
            observations.append(
                TelemetryObservation(
                    threat_type=threat.value,
                    observed_events=parse_int(row.get("observed_events"), "observed_events"),
                    timeframe_years=parse_float(row.get("timeframe_years"), "timeframe_years"),
                )
            )
        except (ValueError, TypeError) as exc:
            errors.append(
                RowError(
                    source_tool=source_tool,
                    row_index=index,
                    reason=str(exc),
                    raw=json.dumps(row, default=str) if isinstance(row, Mapping) else str(row),
                )
            )
    return IngestionResult(
        source_tool=source_tool,
        telemetry=tuple(observations),
        errors=tuple(errors),
    )
