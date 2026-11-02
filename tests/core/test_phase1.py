"""Tests for Phase 1: Priors, statistical distributions, money, and hazard modeling."""

from pathlib import Path

import numpy as np
import pytest
import yaml
from hypothesis import given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st

from app.core.distributions import (
    gamma_poisson_update,
    lognormal_from_ci,
    pert,
    pert_mean,
    pert_variance,
)
from app.core.hazard import (
    adjusted_probability,
    annualise_epss,
    hazard,
    impute_epss_from_cvss,
)
from app.core.money import format_inr, from_crores, from_lakhs, to_crores, to_lakhs

# -----------------------------------------------------------------------------
# Property-based tests for PERT distribution
# -----------------------------------------------------------------------------


@hyp_settings(max_examples=100)
@given(
    a=st.floats(min_value=0.0, max_value=1_000.0),
    diff1=st.floats(min_value=0.0, max_value=500.0),
    diff2=st.floats(min_value=0.0, max_value=500.0),
)
def test_pert_bounds_property(a: float, diff1: float, diff2: float) -> None:
    """Hypothesis test: PERT samples are strictly bounded within [min, max]."""
    m = a + diff1
    b = m + diff2
    samples = pert(a, m, b, size=500)
    assert np.all(samples >= a - 1e-9)
    assert np.all(samples <= b + 1e-9)


def test_pert_mean_analytic_convergence() -> None:
    """Validate sample mean is within 2% of analytical mean at 200,000 draws."""
    a, m, b = 10.0, 35.0, 100.0
    analytic_mu = pert_mean(a, m, b, lam=4.0)
    rng = np.random.default_rng(12345)
    samples = pert(a, m, b, lam=4.0, size=200_000, rng=rng)
    sim_mean = float(np.mean(samples))

    rel_error = abs(sim_mean - analytic_mu) / analytic_mu
    assert rel_error < 0.02, f"Simulated mean {sim_mean} vs analytic {analytic_mu} exceeded 2% diff"


def test_pert_variance_calculation() -> None:
    """Validate analytical variance for degenerate and non-degenerate parameters."""
    assert pert_variance(10.0, 10.0, 10.0) == 0.0
    var = pert_variance(0.0, 50.0, 100.0, lam=4.0)
    assert var > 0.0


# -----------------------------------------------------------------------------
# Lognormal fitting from Confidence Intervals
# -----------------------------------------------------------------------------


def test_lognormal_from_ci_moments() -> None:
    """Check lognormal_from_ci matches target p5 and p95."""
    p5_target = 100_000.0
    p95_target = 5_000_000.0
    mu, sigma, _ = lognormal_from_ci(p5_target, p95_target)

    # Invert back using standard normal quantiles
    from scipy.stats import norm

    z_05 = norm.ppf(0.05)
    z_95 = norm.ppf(0.95)

    p5_calc = np.exp(mu + z_05 * sigma)
    p95_calc = np.exp(mu + z_95 * sigma)

    assert pytest.approx(p5_target, rel=1e-5) == p5_calc
    assert pytest.approx(p95_target, rel=1e-5) == p95_calc


# -----------------------------------------------------------------------------
# Bayesian Gamma-Poisson conjugate update
# -----------------------------------------------------------------------------


def test_gamma_poisson_update_moves_toward_observed() -> None:
    """Check posterior mean moves monotonically toward the observed rate."""
    # Prior: 0.1 events/year (alpha=1, beta=10 -> mean=0.1)
    alpha_0, beta_0 = 1.0, 10.0
    prior_mean = alpha_0 / beta_0
    observed_rate = 2.0  # 4 events in 2 years

    # Observed rate: 2.0 events/year (4 events in 2 years)
    posterior = gamma_poisson_update(alpha_0, beta_0, observed_events=4, years=2.0)
    assert posterior.alpha == 5.0
    assert posterior.beta == 12.0
    assert posterior.mean > prior_mean
    assert posterior.mean < observed_rate  # Shrinkage toward prior
    assert abs(posterior.mean - observed_rate) < abs(prior_mean - observed_rate)

    # Long observation window: posterior approaches sample rate k / T = 2.0
    posterior_long = gamma_poisson_update(alpha_0, beta_0, observed_events=2000, years=1000.0)
    assert pytest.approx(observed_rate, rel=0.01) == posterior_long.mean


# -----------------------------------------------------------------------------
# Hazard & EPSS tests
# -----------------------------------------------------------------------------


@hyp_settings(max_examples=100)
@given(
    p1=st.floats(min_value=0.0001, max_value=0.75),
    diff=st.floats(min_value=0.0001, max_value=0.05),
)
def test_hazard_annualise_epss_monotonicity(p1: float, diff: float) -> None:
    """Verify that hazard(annualise_epss(p)) is strictly monotone in p."""
    p2 = min(0.80, p1 + diff)
    h1 = hazard(annualise_epss(p1))
    h2 = hazard(annualise_epss(p2))
    assert h1 < h2


def test_hazard_zero_and_additive_property() -> None:
    """Verify hazard(0) == 0 and composite rate adds."""
    assert hazard(0.0) == 0.0
    p = 0.2
    ann_p = annualise_epss(p)
    h = hazard(ann_p)
    assert h > 0.0

    # Two identical hazards add in Poisson intensity
    h_combined = h + h
    p_combined = 1.0 - np.exp(-h_combined)
    assert p_combined > ann_p


def test_adjusted_probability_kev_floor_and_exposure() -> None:
    """Verify in_kev applies floor and exposure factor scales odds."""
    # Low EPSS with KEV flag
    p_adj_kev = adjusted_probability(0.01, in_kev=True, exposure="internet")
    assert p_adj_kev >= 0.25

    # Isolated network reduces probability
    p_adj_iso = adjusted_probability(0.20, in_kev=False, exposure="isolated")
    p_adj_net = adjusted_probability(0.20, in_kev=False, exposure="internet")
    assert p_adj_iso < p_adj_net


def test_impute_epss_from_cvss_monotone() -> None:
    """Verify CVSS to EPSS imputation is monotonically increasing and sets flag."""
    p_low, f_low = impute_epss_from_cvss(3.5)
    p_med, f_med = impute_epss_from_cvss(6.0)
    p_high, f_high = impute_epss_from_cvss(8.0)
    p_crit, f_crit = impute_epss_from_cvss(9.8)

    assert f_low and f_med and f_high and f_crit
    assert p_low < p_med < p_high < p_crit


# -----------------------------------------------------------------------------
# Money formatting tests
# -----------------------------------------------------------------------------


def test_format_inr() -> None:
    """Verify INR financial formatting for Crores, Lakhs, and Thousands."""
    assert format_inr(48_200_000) == "₹4.82 Cr"
    assert format_inr(3_750_000) == "₹37.5 L"
    assert format_inr(45_000) == "₹45 K"
    assert format_inr(500) == "₹500"
    assert format_inr(0) == "₹0"
    assert format_inr(-10_000_000) == "-₹1 Cr"
    assert to_crores(10_000_000) == 1.0
    assert to_lakhs(100_000) == 1.0
    assert from_crores(2.5) == 25_000_000.0
    assert from_lakhs(12.0) == 1_200_000.0


# -----------------------------------------------------------------------------
# Priors YAML validity test
# -----------------------------------------------------------------------------


def test_priors_yaml_structure_and_sources() -> None:
    """Verify priors.yaml exists, loads, and contains all required citations and anchors."""
    priors_path = Path("data/priors.yaml")
    assert priors_path.exists(), "data/priors.yaml not found"

    with priors_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    assert "loss_magnitudes" in data
    assert "hazard_model" in data
    assert "threat_event_frequencies" in data

    # Check DPDP Act 2023 anchor
    reg = data["loss_magnitudes"]["regulatory_penalties"]
    assert reg["statutory_cap"] == 2_500_000_000.0
    assert "DPDP" in reg["source"]
    assert reg["confidence"] == "low"

    # Check IBM Data Breach anchor
    ir = data["loss_magnitudes"]["incident_response_cost"]
    assert "IBM" in ir["source"]
    assert ir["confidence"] == "low"
