"""Statistical distributions and Bayesian conjugate update methods for risk modeling.

Pure logic module: zero FastAPI or database dependencies.
Supports Common Random Numbers (CRN) by accepting uniform random vectors `u`.
"""

from typing import NamedTuple

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import stats


class DistributionMoments(NamedTuple):
    mean: float
    variance: float


class GammaPoissonPosterior(NamedTuple):
    alpha: float
    beta: float
    mean: float
    variance: float


def pert_mean(min_val: float, mode_val: float, max_val: float, lam: float = 4.0) -> float:
    """Calculate the exact analytical mean of a Beta-PERT distribution."""
    if min_val == max_val:
        return float(min_val)
    return (float(min_val) + float(lam) * float(mode_val) + float(max_val)) / (float(lam) + 2.0)


def pert_variance(min_val: float, mode_val: float, max_val: float, lam: float = 4.0) -> float:
    """Calculate the exact analytical variance of a Beta-PERT distribution."""
    if min_val >= max_val:
        return 0.0
    # Standard PERT variance formula
    alpha_1 = 1.0 + lam * ((mode_val - min_val) / (max_val - min_val))
    alpha_2 = 1.0 + lam * ((max_val - mode_val) / (max_val - min_val))
    alpha_sum = alpha_1 + alpha_2
    var = (alpha_1 * alpha_2) / (alpha_sum**2 * (alpha_sum + 1.0)) * ((max_val - min_val) ** 2)
    return float(var)


def pert(
    min_val: float,
    mode_val: float,
    max_val: float,
    lam: float = 4.0,
    u: ArrayLike | None = None,
    size: int | None = None,
    rng: np.random.Generator | None = None,
) -> NDArray[np.float64]:
    """Sample from a Beta-PERT distribution.

    Args:
        min_val: Minimum possible value (lower bound).
        mode_val: Most likely value (mode).
        max_val: Maximum possible value (upper bound).
        lam: Shape parameter weighting the mode (default 4.0).
        u: Optional uniform random numbers in (0, 1) for Common Random Numbers.
        size: Number of samples if u is not supplied.
        rng: Optional seeded numpy Generator.
    """
    if min_val > mode_val or mode_val > max_val:
        msg = f"Invalid PERT parameters: min ({min_val}) <= mode ({mode_val}) <= max ({max_val})"
        raise ValueError(msg)

    if u is not None:
        u_arr = np.asarray(u, dtype=np.float64)
    else:
        n = size if size is not None else 1
        gen = rng if rng is not None else np.random.default_rng()
        eps = np.finfo(np.float64).eps
        u_arr = np.clip(gen.uniform(0.0, 1.0, size=n), eps, 1.0 - eps)

    if min_val == max_val:
        return np.full_like(u_arr, fill_value=min_val, dtype=np.float64)

    range_val = max_val - min_val
    alpha_1 = 1.0 + lam * ((mode_val - min_val) / range_val)
    alpha_2 = 1.0 + lam * ((max_val - mode_val) / range_val)

    # Invert uniform values via Beta percent-point function (PPF)
    beta_samples = stats.beta.ppf(u_arr, alpha_1, alpha_2)
    samples: NDArray[np.float64] = min_val + range_val * beta_samples
    return samples


def lognormal_from_ci(
    p5: float,
    p95: float,
    u: ArrayLike | None = None,
    size: int | None = None,
    rng: np.random.Generator | None = None,
) -> tuple[float, float, NDArray[np.float64]]:
    """Fit a lognormal distribution analytically from 5th and 95th percentiles.

    For X ~ Lognormal(mu, sigma), ln(X) ~ Normal(mu, sigma).
    ln(p95) = mu + z_0.95 * sigma
    ln(p5)  = mu - z_0.95 * sigma
    sigma   = (ln(p95) - ln(p5)) / (2 * z_0.95)
    mu      = (ln(p5) + ln(p95)) / 2

    Returns:
        (mu, sigma, samples)
    """
    if p5 <= 0 or p95 <= 0:
        raise ValueError("Lognormal percentiles must be strictly positive")
    if p5 >= p95:
        raise ValueError(f"p5 ({p5}) must be strictly less than p95 ({p95})")

    # z for 95th percentile of standard normal
    z_95 = float(stats.norm.ppf(0.95))  # ~ 1.6448536269514722

    ln_p5 = np.log(p5)
    ln_p95 = np.log(p95)

    sigma = float((ln_p95 - ln_p5) / (2.0 * z_95))
    mu = float((ln_p5 + ln_p95) / 2.0)

    if u is not None:
        u_arr = np.asarray(u, dtype=np.float64)
    elif size is not None or rng is not None:
        n = size if size is not None else 1
        gen = rng if rng is not None else np.random.default_rng()
        eps = np.finfo(np.float64).eps
        u_arr = np.clip(gen.uniform(0.0, 1.0, size=n), eps, 1.0 - eps)
    else:
        u_arr = np.empty(0, dtype=np.float64)

    if u_arr.size > 0:
        z = stats.norm.ppf(u_arr)
        samples = np.exp(mu + sigma * z)
    else:
        samples = np.empty(0, dtype=np.float64)

    return mu, sigma, samples


def gamma_poisson_update(
    alpha_prior: float,
    beta_prior: float,
    observed_events: int | float,
    years: float,
) -> GammaPoissonPosterior:
    """Perform Bayesian conjugate update of Poisson rate parameter with Gamma prior.

    Prior: lambda ~ Gamma(alpha, rate=beta)
    Likelihood: Poisson with k events over T years
    Posterior: lambda | (k, T) ~ Gamma(alpha + k, rate = beta + T)

    Args:
        alpha_prior: Shape parameter of prior Gamma (> 0)
        beta_prior: Rate parameter (inverse scale) of prior Gamma (> 0)
        observed_events: Number of observed incidents (k >= 0)
        years: Observation window in years (T > 0)

    Returns:
        GammaPoissonPosterior named tuple with posterior alpha, beta, mean, and variance.
    """
    if alpha_prior <= 0 or beta_prior <= 0:
        raise ValueError("Gamma prior parameters alpha and beta must be strictly positive")
    if observed_events < 0:
        raise ValueError("Observed events must be non-negative")
    if years <= 0:
        raise ValueError("Observation window in years must be strictly positive")

    alpha_post = float(alpha_prior + observed_events)
    beta_post = float(beta_prior + years)
    post_mean = alpha_post / beta_post
    post_var = alpha_post / (beta_post**2)

    return GammaPoissonPosterior(
        alpha=alpha_post,
        beta=beta_post,
        mean=post_mean,
        variance=post_var,
    )
