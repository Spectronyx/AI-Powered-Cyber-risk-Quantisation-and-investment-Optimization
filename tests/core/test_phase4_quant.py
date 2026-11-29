"""Tests for Sprint 4: FAIR quantification engine, CRN and distribution reporting."""

import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from app.core.catalogs import load_catalogs
from app.core.quant import (
    CacheStats,
    QuantificationRequest,
    ScenarioSampleCache,
    ScenarioSimulation,
    loss_exceedance_curve,
    make_loss_draws,
    run_quantification,
    sample_event_losses,
    summarise_distribution,
    tail_value_at_risk,
    value_at_risk,
    vulnerability_pressure,
)
from app.core.rng import get_rng
from app.ingest.enrich import enrich_findings, load_epss_index, load_kev_set
from app.ingest.scanner import ScannerCsvAdapter
from app.schemas.asset import AssetCreate
from app.schemas.common import InputProvenance
from app.schemas.finding import FindingCreate

DATA_DIR = Path("data")
FIXTURES = DATA_DIR / "fixtures"
CATALOGS = load_catalogs(DATA_DIR)
ASSETS = [
    AssetCreate.model_validate(row)
    for row in json.loads((FIXTURES / "sample_assets.json").read_text(encoding="utf-8"))
]
FINDINGS = enrich_findings(
    ScannerCsvAdapter().parse((FIXTURES / "sample_scanner.csv").read_bytes()).findings,
    load_epss_index((FIXTURES / "epss_sample.csv").read_bytes()),
    load_kev_set((FIXTURES / "kev_sample.json").read_bytes()),
).findings


def _request(**overrides: object) -> QuantificationRequest:
    defaults: dict[str, object] = {
        "catalogs": CATALOGS,
        "assets": ASSETS,
        "findings": FINDINGS,
        "seed": 42,
        "n_trials": 256,
        "input_provenance": InputProvenance.SYNTHETIC,
    }
    defaults.update(overrides)
    return QuantificationRequest(**defaults)  # type: ignore[arg-type]


def test_loss_model_respects_per_event_cap() -> None:
    draws = make_loss_draws((64, 2), get_rng(7))
    losses = sample_event_losses(
        CATALOGS.priors.loss_magnitudes,
        records_held=10_000_000,
        criticality_multiplier=1.0,
        regulatory_applicable=True,
        draws=draws,
    )
    assert losses.shape == (64, 2)
    assert np.all(losses >= 0.0)
    assert float(np.max(losses)) <= CATALOGS.priors.loss_magnitudes.per_event_loss_cap


def test_loss_model_crn_mitigation_is_monotone() -> None:
    draws = make_loss_draws((128, 3), get_rng(11))
    kwargs = {
        "records_held": 100_000,
        "criticality_multiplier": 2.0,
        "regulatory_applicable": False,
        "draws": draws,
    }
    baseline = sample_event_losses(CATALOGS.priors.loss_magnitudes, **kwargs)
    mitigated = sample_event_losses(
        CATALOGS.priors.loss_magnitudes,
        mitigation_factor=np.full((128, 3), 0.5),
        **kwargs,
    )
    np.testing.assert_allclose(mitigated, baseline * 0.5)
    identical = sample_event_losses(
        CATALOGS.priors.loss_magnitudes, mitigation_factor=1.0, **kwargs
    )
    np.testing.assert_allclose(identical, baseline)


def test_regulatory_applicability_increases_expected_loss() -> None:
    draws = make_loss_draws((2048, 1), get_rng(3))
    common = {
        "records_held": 1_000,
        "criticality_multiplier": 1.0,
        "draws": draws,
    }
    plain = sample_event_losses(
        CATALOGS.priors.loss_magnitudes, regulatory_applicable=False, **common
    )
    regulated = sample_event_losses(
        CATALOGS.priors.loss_magnitudes, regulatory_applicable=True, **common
    )
    assert float(np.mean(regulated)) > float(np.mean(plain))


def test_vulnerability_pressure_uses_open_findings_only() -> None:
    subset: Sequence[FindingCreate] = FINDINGS[:20]
    open_pressure = vulnerability_pressure(subset, CATALOGS.priors)
    closed = [f.model_copy(update={"status": "remediated"}) for f in subset]
    assert open_pressure > 0.0
    assert vulnerability_pressure(closed, CATALOGS.priors) == 0.0


def test_engine_is_deterministic() -> None:
    first = run_quantification(_request())
    second = run_quantification(_request())
    assert first.input_hash == second.input_hash
    np.testing.assert_array_equal(first.annual_losses, second.annual_losses)
    assert first.snapshot.org_ale_summary == second.snapshot.org_ale_summary
    assert first.snapshot.input_hash == second.snapshot.input_hash


def test_different_seed_changes_trials_but_not_identifiers() -> None:
    first = run_quantification(_request(seed=42))
    second = run_quantification(_request(seed=43))
    assert first.input_hash == second.input_hash
    assert not np.array_equal(first.annual_losses, second.annual_losses)
    assert first.snapshot.id != second.snapshot.id


def test_distribution_summary_has_all_six_money_fields() -> None:
    summary = run_quantification(_request()).snapshot.org_ale_summary
    assert set(summary.model_dump()) == {"mean", "p10", "p50", "p90", "p95", "p99"}
    assert 0.0 <= summary.p10 <= summary.p50 <= summary.p90 <= summary.p95 <= summary.p99


def test_snapshot_carries_provenance_and_warning() -> None:
    snapshot = run_quantification(_request()).snapshot
    assert snapshot.input_provenance == InputProvenance.SYNTHETIC
    assert "modelled assumptions" in snapshot.assumption_warning
    assert snapshot.n_trials == 256
    assert snapshot.seed == 42


def test_lec_is_monotone_and_probabilities_range() -> None:
    losses = np.exp(get_rng(5).normal(10.0, 2.0, size=512))
    points = loss_exceedance_curve(losses, num_points=11)
    assert len(points) >= 2
    for previous, current in zip(points, points[1:], strict=False):
        assert current.loss_inr >= previous.loss_inr
        assert current.exceedance_probability <= previous.exceedance_probability
    assert points[0].exceedance_probability == 1.0
    assert points[-1].exceedance_probability == 0.0


def test_var_and_tvar_ordering() -> None:
    losses = np.exp(get_rng(9).normal(10.0, 2.0, size=1024))
    assert value_at_risk(losses, 0.95) <= tail_value_at_risk(losses, 0.95)
    with pytest.raises(ValueError, match="level"):
        value_at_risk(losses, 1.0)


def test_asset_allocations_sum_to_organisation_loss() -> None:
    result = run_quantification(_request())
    asset_total: NDArray[np.float64] = np.sum(list(result.by_asset.values()), axis=0)
    np.testing.assert_allclose(asset_total, result.annual_losses, rtol=1e-10, atol=1e-6)
    unit_total: NDArray[np.float64] = np.sum(list(result.by_unit.values()), axis=0)
    np.testing.assert_allclose(unit_total, result.annual_losses, rtol=1e-10, atol=1e-6)


def test_cache_hits_misses_evictions_and_keys() -> None:
    cache: ScenarioSampleCache[ScenarioSimulation] = ScenarioSampleCache(max_entries=2)
    key = ScenarioSampleCache.build_key("abc", "scen_1", 42, 256)
    assert key == "abc:scen_1:42:256:baseline"

    def produce() -> ScenarioSimulation:
        return ScenarioSimulation(
            scenario_id="scen_1",
            annual_losses=np.array([1.0]),
            event_counts=np.array([1]),
            frequency_samples=np.array([1.0]),
            vulnerability_pressure=0.0,
            mean_annual_loss=1.0,
        )

    assert cache.get_or_compute(key, produce) is cache.get_or_compute(key, produce)
    cache.get_or_compute("k1", produce)
    cache.get_or_compute("k2", produce)
    stats: CacheStats = cache.stats()
    assert stats.hits == 1
    assert stats.misses == 3
    assert stats.evictions == 1
    assert stats.entries == 2
    cache.clear()
    assert cache.size == 0


def test_cache_reuse_does_not_change_engine_result() -> None:
    request = _request()
    cache: ScenarioSampleCache[ScenarioSimulation] = ScenarioSampleCache()
    first = run_quantification(request, cache)
    second = run_quantification(request, cache)
    assert cache.stats().hits == len(CATALOGS.scenarios)
    np.testing.assert_array_equal(first.annual_losses, second.annual_losses)


def test_summarise_rejects_empty_distribution() -> None:
    with pytest.raises(ValueError, match="empty"):
        summarise_distribution(np.array([], dtype=np.float64))
