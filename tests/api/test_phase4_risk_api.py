"""Tests for Sprint 4: risk summary HTTP endpoint and snapshot persistence."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.db import get_session, init_db, make_engine
from app.main import app
from app.models.snapshot import RiskSnapshotRecord
from scripts.seed_db import seed_database


@pytest.fixture()
def risk_client(tmp_path: Path) -> Iterator[tuple[TestClient, Engine]]:
    engine = make_engine(f"sqlite:///{tmp_path / 'risk.db'}")
    seed_database(Path("data"), engine)

    def override_session() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as client:
            yield client, engine
    finally:
        app.dependency_overrides.clear()


def test_risk_summary_contract(risk_client: tuple[TestClient, Engine]) -> None:
    client, _ = risk_client
    response = client.get("/api/risk/summary", params={"n_trials": 128, "seed": 7})
    assert response.status_code == 200
    payload = response.json()
    assert set(payload["org_ale_summary"]) == {"mean", "p10", "p50", "p90", "p95", "p99"}
    assert payload["input_provenance"] == "synthetic"
    assert "modelled assumptions" in payload["assumption_warning"]
    assert payload["n_trials"] == 128
    assert payload["seed"] == 7
    assert len(payload["lec_points"]) >= 2
    assert payload["run_info"]["scenarios"] == 6


def test_risk_summary_rollups_are_distributions(risk_client: tuple[TestClient, Engine]) -> None:
    client, _ = risk_client
    payload = client.get("/api/risk/summary", params={"n_trials": 64}).json()
    assert len(payload["by_asset"]) == 200
    assert len(payload["by_unit"]) == 5
    for summary in payload["by_asset"].values():
        assert set(summary) == {"mean", "p10", "p50", "p90", "p95", "p99"}


def test_risk_summary_is_deterministic_and_cached(
    risk_client: tuple[TestClient, Engine],
) -> None:
    client, _ = risk_client
    params = {"n_trials": 64, "seed": 11}
    first = client.get("/api/risk/summary", params=params).json()
    second = client.get("/api/risk/summary", params=params).json()
    assert first["org_ale_summary"] == second["org_ale_summary"]
    assert first["input_hash"] == second["input_hash"]
    assert second["run_info"]["cache_hits"] == 6


def test_risk_summary_persists_snapshot(risk_client: tuple[TestClient, Engine]) -> None:
    client, engine = risk_client
    payload = client.get("/api/risk/summary", params={"n_trials": 32}).json()
    with Session(engine) as session:
        rows = session.exec(select(RiskSnapshotRecord)).all()
        assert len(rows) == 1
        assert rows[0].id == payload["id"]
        assert rows[0].input_hash == payload["input_hash"]
        assert rows[0].seed == payload["seed"]


def test_risk_summary_rejects_empty_database(tmp_path: Path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'empty.db'}")
    init_db(engine)

    def override_session() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as client:
            response = client.get("/api/risk/summary", params={"n_trials": 8})
        assert response.status_code == 422
        assert "make seed" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_risk_summary_rejects_invalid_trials(risk_client: tuple[TestClient, Engine]) -> None:
    client, _ = risk_client
    response = client.get("/api/risk/summary", params={"n_trials": 0})
    assert response.status_code == 422
