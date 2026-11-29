"""Tests for Sprint 3 Track E: ingestion HTTP endpoints."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.db import get_session, init_db, make_engine
from app.main import app
from app.models.finding import FindingRecord, TelemetryObservationRecord

FIXTURES = Path("data/fixtures")


@pytest.fixture()
def api_client(tmp_path: Path) -> Iterator[tuple[TestClient, Engine]]:
    engine = make_engine(f"sqlite:///{tmp_path / 'api.db'}")
    init_db(engine)

    def override_session() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as client:
            yield client, engine
    finally:
        app.dependency_overrides.clear()


def test_scanner_upload_persists_and_carries_provenance(
    api_client: tuple[TestClient, Engine],
) -> None:
    client, engine = api_client
    raw = (FIXTURES / "sample_scanner.csv").read_bytes()
    response = client.post(
        "/api/ingest/scanner",
        files={"file": ("sample_scanner.csv", raw, "text/csv")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["source"] == "scanner"
    assert payload["counts"]["findings"] == 1461
    assert payload["input_provenance"] == "ingested"
    assert "modelled assumptions" in payload["assumption_warning"]
    with Session(engine) as session:
        assert len(session.exec(select(FindingRecord)).all()) == 1461


def test_siem_upload_persists_telemetry(
    api_client: tuple[TestClient, Engine],
) -> None:
    client, engine = api_client
    raw = (FIXTURES / "sample_siem.json").read_bytes()
    response = client.post(
        "/api/ingest/siem",
        files={"file": ("sample_siem.json", raw, "application/json")},
    )
    assert response.status_code == 200
    assert response.json()["counts"]["telemetry"] == 6
    with Session(engine) as session:
        assert len(session.exec(select(TelemetryObservationRecord)).all()) == 6


def test_malformed_upload_returns_400(api_client: tuple[TestClient, Engine]) -> None:
    client, _ = api_client
    response = client.post(
        "/api/ingest/scanner",
        files={"file": ("broken.csv", b"Finding_ID,Asset_ID\nf1,ast-1\n", "text/csv")},
    )
    assert response.status_code == 400
    assert "missing columns" in response.json()["detail"]


def test_health_endpoint_still_works(api_client: tuple[TestClient, Engine]) -> None:
    client, _ = api_client
    assert client.get("/health").json()["status"] == "healthy"
