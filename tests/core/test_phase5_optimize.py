"""Tests for Sprint 5: action effects, MILP, baselines, frontier and CRN comparison."""

import json
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from app.core.catalogs import CatalogBundle, load_catalogs
from app.core.optimize import (
    BASELINE_STRATEGIES,
    MAX_ACTIONS,
    ActionModel,
    ActionProfile,
    brute_force_optimum,
    budget_frontier,
    build_action_model,
    compare_strategies,
    evaluate_portfolio,
    is_feasible,
    retention_factors,
    run_baselines,
    solve_milp,
    surrogate_objective,
)
from app.core.quant import QuantificationRequest, run_quantification
from app.ingest.enrich import enrich_findings, load_epss_index, load_kev_set
from app.ingest.scanner import ScannerCsvAdapter
from app.schemas.asset import AssetCreate
from app.schemas.common import InputProvenance, PostureMetricName
from app.schemas.finding import FindingCreate, PostureMetricCreate

DATA_DIR = Path("data")
FIXTURES = DATA_DIR / "fixtures"
CATALOGS: CatalogBundle = load_catalogs(DATA_DIR)
ASSETS: list[AssetCreate] = [
    AssetCreate.model_validate(row)
    for row in json.loads((FIXTURES / "sample_assets.json").read_text(encoding="utf-8"))
]
FINDINGS: Sequence[FindingCreate] = enrich_findings(
    ScannerCsvAdapter().parse((FIXTURES / "sample_scanner.csv").read_bytes()).findings,
    load_epss_index((FIXTURES / "epss_sample.csv").read_bytes()),
    load_kev_set((FIXTURES / "kev_sample.json").read_bytes()),
).findings
OBSERVED_AT = datetime(2026, 1, 1)


def _request(**overrides: object) -> QuantificationRequest:
    defaults: dict[str, object] = {
        "catalogs": CATALOGS,
        "assets": ASSETS,
        "findings": FINDINGS,
        "seed": 42,
        "n_trials": 64,
        "input_provenance": InputProvenance.SYNTHETIC,
    }
    defaults.update(overrides)
    return QuantificationRequest(**defaults)  # type: ignore[arg-type]


BASELINE = run_quantification(_request())


def _model(posture: Sequence[PostureMetricCreate] = ()) -> ActionModel:
    return build_action_model(CATALOGS, BASELINE, ASSETS, FINDINGS, posture)


def _toy_model() -> ActionModel:
    """Small synthetic model with a dependency and an exclusion for constraint tests."""
    profiles = (
        ActionProfile(
            action_id="a",
            name="A",
            cost_inr=2.0,
            effort_hours=2,
            effects={"s1": 0.5},
            depends_on=(),
            excludes=("c",),
            removes_findings=frozenset(),
            linear_benefit_inr=10.0,
        ),
        ActionProfile(
            action_id="b",
            name="B",
            cost_inr=3.0,
            effort_hours=3,
            effects={"s1": 0.4},
            depends_on=("a",),
            excludes=(),
            removes_findings=frozenset(),
            linear_benefit_inr=8.0,
        ),
        ActionProfile(
            action_id="c",
            name="C",
            cost_inr=4.0,
            effort_hours=4,
            effects={"s2": 0.3},
            depends_on=(),
            excludes=("a",),
            removes_findings=frozenset(),
            linear_benefit_inr=6.0,
        ),
    )
    return ActionModel(
        profiles=profiles,
        baseline_eal_inr={"s1": 20.0, "s2": 20.0},
        lambda_overlap=0.25,
    )


def test_action_model_uses_catalog_effects_and_asset_scope() -> None:
    model = _model()
    mfa = next(p for p in model.profiles if p.action_id == "act_mfa_privileged")
    dlp = next(p for p in model.profiles if p.action_id == "act_dlp_and_tokenization")
    assert mfa.effect_on("scen_account_takeover") == pytest.approx(0.85)
    assert 0.0 < dlp.effect_on("scen_data_exfiltration") < 0.70
    assert dlp.effect_on("scen_ddos") == 0.0
    assert model.lambda_overlap == pytest.approx(0.15)


def test_posture_observation_reduces_effectiveness() -> None:
    posture = (
        PostureMetricCreate(
            id="pm-test",
            asset_id="ast-001",
            metric=PostureMetricName.MFA_COVERAGE,
            value=0.45,
            source_tool="iam",
            observed_at=OBSERVED_AT,
        ),
    )
    model = _model(posture)
    mfa = next(p for p in model.profiles if p.action_id == "act_mfa_privileged")
    assert mfa.effect_on("scen_account_takeover") == pytest.approx(0.85 * (0.45 / 0.90))


def test_retention_factors_combine_multiplicatively() -> None:
    model = _model()
    selected = frozenset({"act_mfa_privileged", "act_edr_managed"})
    factors = retention_factors(model, selected, tuple(model.baseline_eal_inr))
    takeover = factors["scen_account_takeover"]
    assert takeover == pytest.approx(1.0 - 0.85)
    ransomware = factors["scen_ransomware"]
    assert ransomware == pytest.approx(1.0 - 0.75)


def test_feasibility_enforces_budget_effort_dependency_and_exclusion() -> None:
    model = _toy_model()
    assert is_feasible(model, frozenset({"a"}), 2.0)
    assert not is_feasible(model, frozenset({"a"}), 1.0)
    assert not is_feasible(model, frozenset({"a", "b"}), 5.0, effort_limit_hours=4)
    assert is_feasible(model, frozenset({"a", "b"}), 5.0, effort_limit_hours=5)
    assert not is_feasible(model, frozenset({"b"}), 10.0)
    assert not is_feasible(model, frozenset({"a", "c"}), 10.0)
    with pytest.raises(ValueError, match="unknown action ids"):
        is_feasible(model, frozenset({"missing"}), 10.0)


def test_milp_respects_dependency_and_exclusion() -> None:
    model = _toy_model()
    result = solve_milp(model, 5.0)
    assert result.success
    assert result.status == "optimal"
    assert result.selected_actions == ("a", "b")
    assert surrogate_objective(model, frozenset(result.selected_actions)) == pytest.approx(
        result.surrogate_objective_inr
    )


def test_milp_matches_brute_force_on_catalog() -> None:
    model = _model()
    budget = 10_000_000.0
    optimal = solve_milp(model, budget)
    exhaustive = brute_force_optimum(model, budget)
    assert optimal.success
    assert surrogate_objective(model, frozenset(optimal.selected_actions)) == pytest.approx(
        exhaustive.surrogate_objective_inr, rel=1e-9
    )


def test_brute_force_rejects_large_catalogs() -> None:
    profiles = tuple(
        ActionProfile(
            action_id=f"a{index}",
            name=f"A{index}",
            cost_inr=1.0,
            effort_hours=1,
            effects={"s1": 0.1},
            depends_on=(),
            excludes=(),
            removes_findings=frozenset(),
            linear_benefit_inr=1.0,
        )
        for index in range(MAX_ACTIONS + 1)
    )
    large = ActionModel(profiles=profiles, baseline_eal_inr={"s1": 10.0}, lambda_overlap=0.1)
    with pytest.raises(ValueError, match="brute force supports"):
        brute_force_optimum(large, 10.0)


def test_baselines_are_deterministic_and_feasible() -> None:
    model = _model()
    budget = 10_000_000.0
    first = run_baselines(model, CATALOGS, FINDINGS, ASSETS, budget, 42)
    second = run_baselines(model, CATALOGS, FINDINGS, ASSETS, budget, 42)
    assert set(first) == set(BASELINE_STRATEGIES)
    assert first == second
    for selected in first.values():
        assert is_feasible(model, frozenset(selected), budget)


def test_random_baseline_changes_with_seed() -> None:
    model = _model()
    budget = 20_000_000.0
    first = run_baselines(model, CATALOGS, FINDINGS, ASSETS, budget, 1)
    second = run_baselines(model, CATALOGS, FINDINGS, ASSETS, budget, 2)
    assert first["random"] != second["random"]


def test_frontier_objectives_are_monotone_with_a_knee() -> None:
    model = _model()
    points = budget_frontier(model, 20_000_000.0, points=7)
    assert len(points) == 7
    assert all(is_feasible(model, frozenset(p.selected_actions), p.budget_inr) for p in points)
    objectives = [p.surrogate_objective_inr for p in points]
    assert objectives == sorted(objectives)
    assert sum(1 for p in points if p.is_knee) == 1


def test_portfolio_evaluation_uses_crn_and_emits_only_distributions() -> None:
    request = _request()
    model = _model()
    selected = ("act_mfa_privileged", "act_edr_managed")
    first = evaluate_portfolio(
        CATALOGS, request, BASELINE, model, "milp", selected, request.seed
    )
    second = evaluate_portfolio(
        CATALOGS, request, BASELINE, model, "milp", selected, request.seed
    )
    assert first.benefit_summary == second.benefit_summary
    assert first.benefit_summary.mean > 0.0
    assert first.benefit_summary.p10 >= 0.0
    assert first.residual_ale_summary.mean < first.baseline_ale_summary.mean
    for summary in (
        first.cost_summary,
        first.benefit_summary,
        first.net_benefit_summary,
        first.residual_ale_summary,
    ):
        assert set(summary.model_dump()) == {
            "mean",
            "p10",
            "p50",
            "p90",
            "p95",
            "p99",
        }


def test_compare_evaluates_every_strategy_with_shared_draws() -> None:
    request = _request()
    model = _model()
    evaluations = compare_strategies(CATALOGS, model, request, BASELINE, 10_000_000.0)
    names = {evaluation.strategy for evaluation in evaluations}
    assert {
        "baseline",
        "milp",
        "severity_first",
        "kev_first",
        "greedy_ratio",
        "random",
        "brute_force",
    } <= names
    for evaluation in evaluations:
        np.testing.assert_allclose(
            evaluation.baseline_ale_summary.mean,
            BASELINE.snapshot.org_ale_summary.mean,
            rtol=1e-12,
        )
        assert evaluation.benefit_summary.p10 >= 0.0
