"""Tests for Sprint 6 HTTP endpoints and live/scheduler plumbing."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.api.events import EventHub
from app.db import get_session, make_engine
from app.main import app
from app.models.snapshot import RiskSnapshotRecord
from app.schemas.common import DistributionSummary, InputProvenance
from app.schemas.events import RiskUpdateEvent
from scripts.seed_db import seed_database

DISTRIBUTION_KEYS = {"mean", "p10", "p50", "p90", "p95", "p99"}


@pytest.fixture()
def phase6_client(tmp_path: Path) -> Iterator[TestClient]:
    engine: Engine = make_engine(f"sqlite:///{tmp_path / 'phase6.db'}")
    seed_database(Path("data"), engine)

    def override_session() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _assert_provenance(payload: dict[str, object]) -> None:
    assert payload["input_provenance"] in {"synthetic", "public_prior", "ingested"}
    assert "modelled assumptions" in str(payload["assumption_warning"])


def _assert_distribution(payload: dict[str, object]) -> None:
    assert set(payload) == DISTRIBUTION_KEYS
    assert float(payload["p10"]) <= float(payload["p99"])


def test_assets_endpoint_returns_inventory(phase6_client: TestClient) -> None:
    payload = phase6_client.get("/api/assets").json()
    _assert_provenance(payload)
    assert payload["total_assets"] == 200
    assert len(payload["business_units"]) == 5
    assert len(payload["assets"]) == 200


def test_scenario_catalog_and_what_if_are_distribution_first(
    phase6_client: TestClient,
) -> None:
    catalog = phase6_client.get("/api/scenarios/catalog").json()
    _assert_provenance(catalog)
    assert len(catalog["scenarios"]) == 6

    payload = {
        "name": "test",
        "criticality_delta": {"ast-0001": 1},
        "finding_status": {"fnd-00002": "remediated"},
        "tef_multiplier": {"scen_account_takeover": 2.0},
        "budget_inr": 10_000_000,
        "n_trials": 16,
        "seed": 7,
    }
    first = phase6_client.post("/api/scenarios/what-if", json=payload)
    assert first.status_code == 200
    result = first.json()
    _assert_provenance(result)
    assert result["applied"] == {
        "criticality_delta": 1,
        "finding_status": 1,
        "tef_multiplier": 1,
        "action_effect_multiplier": 0,
    }
    for key in (
        "baseline_ale_summary",
        "scenario_ale_summary",
        "delta_ale_summary",
        "portfolio",
        "portfolio_cost_summary",
        "portfolio_benefit_summary",
    ):
        _assert_distribution(result[key])
    assert len(result["by_scenario_delta"]) == 6
    assert result["transformed_input_hash"]

    second = phase6_client.post("/api/scenarios/what-if", json=payload).json()
    assert second["delta_ale_summary"] == result["delta_ale_summary"]
    assert second["recommended_actions"] == result["recommended_actions"]


def test_what_if_rejects_unknown_identifiers(phase6_client: TestClient) -> None:
    response = phase6_client.post(
        "/api/scenarios/what-if",
        json={"criticality_delta": {"missing": 1}, "budget_inr": 1000, "n_trials": 8},
    )
    assert response.status_code == 422
    assert "unknown ids" in response.json()["detail"]


def test_framework_maps_and_coverage(phase6_client: TestClient) -> None:
    maps = phase6_client.get("/api/frameworks/maps").json()
    _assert_provenance(maps)
    assert len(maps["frameworks"]) == 5

    coverage = phase6_client.get(
        "/api/frameworks/coverage",
        params={"actions": "act_mfa_privileged", "framework": "cis_v8"},
    ).json()
    _assert_provenance(coverage)
    assert coverage["selected_actions"] == ["act_mfa_privileged"]
    assert len(coverage["coverage"]) == 1
    item = coverage["coverage"][0]
    assert item["total_controls"] == 7
    assert item["covered_controls"] + item["partial_controls"] + item["gap_controls"] == 7


def test_nlq_endpoint_quotes_tool_output(phase6_client: TestClient) -> None:
    response = phase6_client.post(
        "/api/nlq/query",
        json={
            "question": "what is our annual loss distribution",
            "n_trials": 16,
            "seed": 5,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    _assert_provenance(payload)
    assert payload["intent"] == "risk_summary"
    assert payload["tool_calls"][0]["name"] == "risk_summary"
    assert payload["numbers_quoted_from_tools"] is True
    assert payload["llm_used"] is False
    assert len(payload["tool_results"]) == 1
    _assert_distribution(payload["tool_results"][0]["org_ale_summary"])


def test_nlq_help_needs_no_tool_call(phase6_client: TestClient) -> None:
    payload = phase6_client.post(
        "/api/nlq/query", json={"question": "help"}
    ).json()
    assert payload["intent"] == "help"
    assert payload["tool_calls"] == []
    assert payload["numbers_quoted_from_tools"] is True


def test_event_hub_broadcasts_to_connected_loop() -> None:
    hub = EventHub()
    event = RiskUpdateEvent(
        generated_at=datetime.now(UTC),
        run_id="run-test",
        input_hash="hash-test",
        org_ale_summary=DistributionSummary(
            mean=1.0, p10=1.0, p50=1.0, p90=1.0, p95=1.0, p99=1.0
        ),
        input_provenance=InputProvenance.SYNTHETIC,
    )

    async def receive_one() -> str:
        queue: asyncio.Queue[str] = asyncio.Queue()
        hub.bind_loop(asyncio.get_running_loop())
        hub._subscribers.add(queue)  # noqa: SLF001 - hub is tested as a unit
        assert hub.publish(event) == 1
        try:
            return await asyncio.wait_for(queue.get(), timeout=1.0)
        finally:
            hub._subscribers.clear()  # noqa: SLF001

    message = asyncio.run(receive_one())
    assert '"run_id":"run-test"' in message


def test_scheduler_one_shot_persists_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.scheduler as scheduler_module

    engine = make_engine(f"sqlite:///{tmp_path / 'scheduler.db'}")
    seed_database(Path("data"), engine)
    monkeypatch.setattr(scheduler_module, "get_engine", lambda: engine)

    snapshot = scheduler_module.requantify_once(n_trials=16, publish=False)
    assert snapshot is not None

    with Session(engine) as session:
        rows = session.exec(select(RiskSnapshotRecord)).all()
    assert len(rows) == 1
    assert rows[0].id == snapshot.id
