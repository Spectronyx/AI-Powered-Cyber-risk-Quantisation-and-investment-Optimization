"""EPSS and CVSS to hazard rate conversion module.

Pure logic module: zero FastAPI or database dependencies.
Converts empirical exploit likelihoods into additive Poisson hazard rates.
"""

from typing import Any

import numpy as np


def annualise_epss(p30: float) -> float:
    """Annualise a 30-day EPSS probability.

    Formula:
        p_annual = 1 - (1 - p30) ** (365 / 30)
    """
    p_clipped = float(np.clip(p30, 0.0, 1.0))
    exponent = 365.0 / 30.0
    return float(1.0 - (1.0 - p_clipped) ** exponent)


def cvss_imputation_bucket(cvss: float | None) -> str:
    """Return the sourced CVSS band name used by ``cvss_to_epss_imputation``."""
    if cvss is None or np.isnan(cvss):
        return "none_low"
    score = float(cvss)
    if score < 4.0:
        return "none_low"
    if score < 7.0:
        return "medium"
    if score < 9.0:
        return "high"
    return "critical"


def impute_epss_from_cvss(
    cvss: float | None,
    cfg: dict[str, Any] | None = None,
) -> tuple[float, bool]:
    """Map CVSS to a 30-day EPSS proxy when EPSS is missing via a monotone lookup.

    Returns:
        (p30_imputed, epss_imputed)
    """
    bucket = cvss_imputation_bucket(cvss)
    default_by_bucket = {
        "none_low": (0.001 if cvss is not None else 0.005),
        "medium": 0.005,
        "high": 0.030,
        "critical": 0.120,
    }
    if cfg:
        bands = cfg.get("hazard_model", {}).get("cvss_to_epss_imputation", {})
        custom = bands.get(bucket)
        if custom:
            return float(custom.get("mode", default_by_bucket[bucket])), True
    return float(default_by_bucket[bucket]), True


def adjusted_probability(
    p_annual: float,
    in_kev: bool,
    exposure: str = "internal",
    asset_internet_facing: bool = False,
    cfg: dict[str, Any] | None = None,
) -> float:
    """Adjust annualized exploitation probability based on CISA KEV status and network exposure.

    Steps:
        1. If in_kev: p = max(p, kev_floor)
        2. Convert to odds: odds = p / (1 - p)
        3. Multiply odds by exposure factor (internet=1.0, internal=0.35, isolated=0.05)
        4. Convert back to probability: p = odds / (1 + odds)
        5. Clip to [0, 0.999]
    """
    kev_floor = 0.25
    internet_uplift = 1.5
    exposure_factors: dict[str, float] = {
        "internet": 1.0,
        "internal": 0.35,
        "isolated": 0.05,
    }

    if cfg:
        hazard_cfg = cfg.get("hazard_model", {})
        kev_floor = float(hazard_cfg.get("kev_floor", {}).get("mode", kev_floor))
        uplift = hazard_cfg.get("asset_internet_facing_uplift")
        if uplift:
            internet_uplift = float(uplift.get("mode", internet_uplift))
        custom_exp = hazard_cfg.get("exposure_factors", {})
        if custom_exp:
            exposure_factors = {
                str(k): float(v.get("mode", exposure_factors.get(str(k), 0.35)))
                for k, v in custom_exp.items()
            }

    p = float(np.clip(p_annual, 0.0, 0.999))
    if in_kev:
        p = max(p, kev_floor)

    # Convert to odds
    if p >= 0.999:
        odds = 999.0
    else:
        odds = p / (1.0 - p)

    # Exposure factor lookup (normalize key)
    exp_key = str(exposure).lower()
    factor = exposure_factors.get(exp_key, 0.35)

    # If asset itself is internet-facing and exposure is marked internal,
    # the attack surface has higher potential reachable path
    if asset_internet_facing and exp_key != "internet":
        factor = min(1.0, factor * internet_uplift)

    adj_odds = odds * factor
    adj_p = adj_odds / (1.0 + adj_odds)

    return float(np.clip(adj_p, 0.0, 0.999))


def hazard(p: float) -> float:
    """Compute the Poisson hazard rate from an annual probability.

    Formula:
        hazard(p) = -ln(1 - p)

    Under a Poisson process with rate lambda = hazard(p):
        P(Events >= 1) = 1 - exp(-lambda) = p

    Hazards are strictly additive across independent findings:
        lambda_total = sum_f hazard(p_f)
    """
    p_val = float(p)
    if p_val <= 0.0:
        return 0.0
    # Guard against log(0) at p == 1.0 while preserving monotonicity across (0, 1)
    p_safe = min(p_val, 1.0 - 1e-12)
    return float(-np.log(1.0 - p_safe))
