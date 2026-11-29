"""Tests for Sprint 3 Track B: SQLModel tables and idempotent seeding."""

from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session, select

from app.db import init_db, make_engine
from app.models.asset import AssetRecord
from app.models.control import ActionRecord
from app.models.finding import FindingRecord, PostureMetricRecord, TelemetryObservationRecord
from app.models.scenario import ScenarioRecord
from app.models.snapshot import RiskSnapshotRecord
from scripts.seed_db import seed_database


def test_all_tables_round_trip(tmp_path: Path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'roundtrip.db'}")
    init_db(engine)
    now = datetime.now(UTC)

    with Session(engine) as session:
        session.add(
            AssetRecord(
                id="ast-1",
                name="Test",
                type="database",
                business_unit="Retail",
                criticality=4,
                internet_facing=False,
                records_held=100,
                revenue_per_hour_inr=1000.0,
                downtime_tolerance_hours=4.0,
                owner="owner@example.in",
            )
        )
        session.add(
            FindingRecord(
                id="f-1",
                asset_id="ast-1",
                source_tool="scanner",
                cve_id="CVE-2024-0001",
                title="Test finding",
                cvss=7.5,
                epss_30d=0.1,
                in_kev=True,
                exposure="internal",
                status="open",
                first_seen=now,
                last_seen=now,
                finding_type="vulnerability",
            )
        )
        session.add(
            PostureMetricRecord(
                id="pm-1",
                asset_id="org",
                metric="mfa_coverage",
                value=0.9,
                source_tool="iam",
                observed_at=now,
            )
        )
        session.add(
            TelemetryObservationRecord(
                id="siem:ransomware",
                source_tool="siem",
                threat_type="ransomware",
                observed_events=2,
                timeframe_years=1.0,
            )
        )
        session.add(
            ScenarioRecord(id="s-1", name="ransomware", mode="vuln_driven", payload_json="{}")
        )
        session.add(ActionRecord(id="a-1", name="MFA", kind="control", payload_json="{}"))
        session.add(
            RiskSnapshotRecord(
                id="snap-1",
                run_id="run-1",
                org_ale_summary_json="{}",
                by_unit_json="{}",
                by_asset_json="{}",
                lec_points_json="[]",
                input_hash="abc",
                n_trials=10,
                seed=42,
            )
        )
        session.commit()

        assert session.exec(select(AssetRecord)).one().criticality == 4
        assert session.exec(select(FindingRecord)).one().cve_id == "CVE-2024-0001"
        assert session.exec(select(PostureMetricRecord)).one().metric == "mfa_coverage"
        assert session.exec(select(TelemetryObservationRecord)).one().observed_events == 2
        assert session.exec(select(ScenarioRecord)).one().name == "ransomware"
        assert session.exec(select(ActionRecord)).one().kind == "control"
        assert session.exec(select(RiskSnapshotRecord)).one().seed == 42


def test_seed_database_is_idempotent(tmp_path: Path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'seed.db'}")
    first = seed_database(Path("data"), engine)
    second = seed_database(Path("data"), engine)

    assert first.assets == second.assets == 200
    assert first.scenarios == second.scenarios == 6
    assert first.actions == second.actions == 7
    assert first.findings == second.findings == 1461
    assert first.posture_metrics == second.posture_metrics == 17
    assert first.telemetry == second.telemetry == 6
    assert first.errors == second.errors == 0

    with Session(engine) as session:
        assert len(session.exec(select(AssetRecord)).all()) == 200
        assert len(session.exec(select(FindingRecord)).all()) == 1461
        assert len(session.exec(select(ScenarioRecord)).all()) == 6
