"""Tests for Sprint 5: portfolio optimisation HTTP endpoints."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session

from app.db import get_session, make_engine
from app.main import app
from scripts.seed_db import seed_database

DISTRIBUTION_KEYS = {"mean", "p10", "p50", "p90", "p95", "p99"}


@pytest.fixture()
def optimize_client(tmp_path: Path) -> Iterator[TestClient]:
    engine: Engine = make_engine(f"sqlite:///{tmp_path / 'optimize.db'}")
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


def _assert_money_contract(payload: dict[str, object]) -> None:
    assert payload["input_provenance"] == "synthetic"
    assert "modelled assumptions" in str(payload["assumption_warning"])


def test_actions_endpoint_exposes_cost_distributions(
    optimize_client: TestClient,
) -> None:
    payload = optimize_client.get(
        "/api/optimize/actions", params={"n_trials": 32, "seed": 7}
    ).json()
    _assert_money_contract(payload)
    assert len(payload["actions"]) == 7
    for action in payload["actions"]:
        assert set(action["cost_summary"]) == DISTRIBUTION_KEYS
        assert action["cost_summary"]["p10"] <= action["cost_summary"]["p99"]


def test_recommendation_endpoint_contract_and_determinism(
    optimize_client: TestClient,
) -> None:
    params = {"budget_inr": 10_000_000, "n_trials": 64, "seed": 11}
    first = optimize_client.get("/api/optimize/recommendation", params=params).json()
    second = optimize_client.get("/api/optimize/recommendation", params=params).json()
    assert first["status"] == "optimal"
    assert first["selected_actions"] == second["selected_actions"]
    assert first["portfolio"] == second["portfolio"]
    _assert_money_contract(first)
    portfolio = first["portfolio"]
    for key in (
        "cost_summary",
        "benefit_summary",
        "net_benefit_summary",
        "residual_ale_summary",
        "baseline_ale_summary",
    ):
        assert set(portfolio[key]) == DISTRIBUTION_KEYS
    assert len(portfolio["by_scenario_residual"]) == 6


def test_frontier_endpoint_has_distributions_and_one_knee(
    optimize_client: TestClient,
) -> None:
    payload = optimize_client.get(
        "/api/optimize/frontier",
        params={"max_budget_inr": 20_000_000, "points": 5, "n_trials": 32, "seed": 3},
    ).json()
    _assert_money_contract(payload)
    assert len(payload["points"]) == 5
    assert sum(1 for point in payload["points"] if point["is_knee"]) == 1
    assert payload["knee_index"] is not None
    for point in payload["points"]:
        assert set(point["portfolio"]["residual_ale_summary"]) == DISTRIBUTION_KEYS


def test_compare_endpoint_reports_all_strategies(optimize_client: TestClient) -> None:
    payload = optimize_client.get(
        "/api/optimize/compare",
        params={"budget_inr": 10_000_000, "n_trials": 32, "seed": 5},
    ).json()
    _assert_money_contract(payload)
    names = {item["strategy"] for item in payload["strategies"]}
    assert {
        "baseline",
        "milp",
        "severity_first",
        "kev_first",
        "greedy_ratio",
        "random",
        "brute_force",
    } <= names
    assert payload["best_strategy_by_mean_net_benefit"] in names
    for item in payload["strategies"]:
        assert set(item["net_benefit_summary"]) == DISTRIBUTION_KEYS


def test_evaluate_endpoint_enforces_constraints_and_provenance(
    optimize_client: TestClient,
) -> None:
    unknown = optimize_client.post(
        "/api/optimize/evaluate",
        json={"action_ids": ["missing"], "budget_inr": 10_000_000, "n_trials": 16},
    )
    assert unknown.status_code == 422

    infeasible = optimize_client.post(
        "/api/optimize/evaluate",
        json={
            "action_ids": ["act_mfa_privileged"],
            "budget_inr": 1_000_000,
            "n_trials": 16,
        },
    )
    assert infeasible.status_code == 422

    valid = optimize_client.post(
        "/api/optimize/evaluate",
        json={
            "action_ids": ["act_mfa_privileged"],
            "budget_inr": 10_000_000,
            "n_trials": 32,
            "seed": 9,
        },
    )
    assert valid.status_code == 200
    payload = valid.json()
    _assert_money_contract(payload)
    assert payload["portfolio"]["action_ids"] == ["act_mfa_privileged"]
    assert set(payload["portfolio"]["benefit_summary"]) == DISTRIBUTION_KEYS


def test_optimize_endpoints_reject_invalid_trials(optimize_client: TestClient) -> None:
    response = optimize_client.get(
        "/api/optimize/recommendation", params={"n_trials": 0}
    )
    assert response.status_code == 422
