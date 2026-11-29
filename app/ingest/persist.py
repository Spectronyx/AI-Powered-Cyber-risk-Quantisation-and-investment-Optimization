"""Idempotent persistence of canonical records and risk snapshots to SQLite."""

import json
from collections.abc import Sequence

from sqlmodel import Session

from app.ingest.base import TelemetryObservation
from app.models.asset import AssetRecord
from app.models.finding import FindingRecord, PostureMetricRecord, TelemetryObservationRecord
from app.models.snapshot import RiskSnapshotRecord
from app.schemas.asset import AssetCreate
from app.schemas.finding import FindingCreate, PostureMetricCreate
from app.schemas.snapshot import RiskSnapshotResponse


def _upsert(
    session: Session,
    model: type[AssetRecord]
    | type[FindingRecord]
    | type[PostureMetricRecord]
    | type[TelemetryObservationRecord],
    record_id: str,
    data: dict[str, object],
) -> bool:
    """Insert or update one row; returns True when a new row was inserted."""
    existing = session.get(model, record_id)
    if existing is None:
        session.add(model.model_validate(data))
        return True
    for key, value in data.items():
        setattr(existing, key, value)
    return False


def upsert_assets(session: Session, assets: Sequence[AssetCreate]) -> tuple[int, int]:
    """Upsert assets; returns (inserted, updated)."""
    inserted = sum(
        _upsert(session, AssetRecord, asset.id, asset.model_dump()) for asset in assets
    )
    session.commit()
    return inserted, len(assets) - inserted


def upsert_findings(session: Session, findings: Sequence[FindingCreate]) -> tuple[int, int]:
    """Upsert findings; returns (inserted, updated)."""
    inserted = sum(
        _upsert(session, FindingRecord, finding.id, finding.model_dump()) for finding in findings
    )
    session.commit()
    return inserted, len(findings) - inserted


def upsert_posture_metrics(
    session: Session,
    metrics: Sequence[PostureMetricCreate],
) -> tuple[int, int]:
    """Upsert posture observations; returns (inserted, updated)."""
    inserted = sum(
        _upsert(session, PostureMetricRecord, metric.id, metric.model_dump()) for metric in metrics
    )
    session.commit()
    return inserted, len(metrics) - inserted


def upsert_telemetry(
    session: Session,
    observations: Sequence[TelemetryObservation],
    source_tool: str,
) -> tuple[int, int]:
    """Upsert SIEM observations keyed by source and threat type; returns (inserted, updated)."""
    inserted = 0
    for observation in observations:
        record_id = f"{source_tool}:{observation.threat_type}"
        data = {
            "id": record_id,
            "source_tool": source_tool,
            "threat_type": observation.threat_type,
            "observed_events": observation.observed_events,
            "timeframe_years": observation.timeframe_years,
        }
        inserted += int(_upsert(session, TelemetryObservationRecord, record_id, data))
    session.commit()
    return inserted, len(observations) - inserted


def upsert_snapshot(session: Session, snapshot: RiskSnapshotResponse) -> None:
    """Upsert one deterministic snapshot so repeated risk runs stay idempotent."""
    by_unit_json = json.dumps(
        {unit: summary.model_dump() for unit, summary in snapshot.by_unit.items()}
    )
    by_asset_json = json.dumps(
        {asset_id: summary.model_dump() for asset_id, summary in snapshot.by_asset.items()}
    )
    lec_points_json = "[" + ",".join(point.model_dump_json() for point in snapshot.lec_points) + "]"
    values: dict[str, object] = {
        "created_at": snapshot.created_at,
        "run_id": snapshot.run_id,
        "org_ale_summary_json": snapshot.org_ale_summary.model_dump_json(),
        "by_unit_json": by_unit_json,
        "by_asset_json": by_asset_json,
        "lec_points_json": lec_points_json,
        "input_hash": snapshot.input_hash,
        "n_trials": snapshot.n_trials,
        "seed": snapshot.seed,
    }
    existing = session.get(RiskSnapshotRecord, snapshot.id)
    if existing is None:
        session.add(
            RiskSnapshotRecord(
                id=snapshot.id,
                created_at=snapshot.created_at,
                run_id=snapshot.run_id,
                org_ale_summary_json=snapshot.org_ale_summary.model_dump_json(),
                by_unit_json=by_unit_json,
                by_asset_json=by_asset_json,
                lec_points_json=lec_points_json,
                input_hash=snapshot.input_hash,
                n_trials=snapshot.n_trials,
                seed=snapshot.seed,
            )
        )
    else:
        for key, value in values.items():
            setattr(existing, key, value)
    session.commit()
