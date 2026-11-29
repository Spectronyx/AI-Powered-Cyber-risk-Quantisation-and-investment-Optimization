"""Per-scenario Monte Carlo simulation of event frequency and annual loss.

Pure module: no FastAPI, SQLModel or database imports. Common Random Numbers are
guaranteed by passing the same ``SimulationDraws`` to every compared run.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy import stats

from app.core.distributions import pert
from app.core.hazard import (
    adjusted_probability,
    annualise_epss,
    cvss_imputation_bucket,
    hazard,
)
from app.core.quant.loss_model import LossDraws, make_loss_draws, sample_event_losses
from app.core.rng import derive_scenario_seed, generate_uniform_vector, get_rng
from app.schemas.common import FindingStatus
from app.schemas.finding import FindingCreate
from app.schemas.priors import Priors
from app.schemas.scenario import ThreatScenario

EventLossArray = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class SimulationDraws:
    """Deterministic uniforms shared by baseline and mitigation simulations."""

    loss: LossDraws
    tef: dict[str, NDArray[np.float64]]
    counts: dict[str, NDArray[np.float64]]
    systemic_shock: NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class ScenarioSimulation:
    """Simulation output for one threat scenario over the whole organisation."""

    scenario_id: str
    annual_losses: EventLossArray
    event_counts: NDArray[np.int64]
    frequency_samples: EventLossArray
    vulnerability_pressure: float
    mean_annual_loss: float


def make_simulation_draws(
    scenario_ids: Sequence[str],
    shape: tuple[int, int],
    sigma_sys: float,
    seed: int,
    n_trials: int,
) -> SimulationDraws:
    """Create every uniform vector once, keyed by scenario, with derived seeds."""
    loss = make_loss_draws(shape, get_rng(derive_scenario_seed(seed, "loss-draws")))
    tef = {
        sid: generate_uniform_vector(
            get_rng(derive_scenario_seed(seed, f"tef:{sid}")), n_trials
        )
        for sid in scenario_ids
    }
    counts = {
        sid: generate_uniform_vector(
            get_rng(derive_scenario_seed(seed, f"counts:{sid}")), n_trials
        )
        for sid in scenario_ids
    }
    shock_rng = get_rng(derive_scenario_seed(seed, "systemic-shock"))
    z = stats.norm.ppf(generate_uniform_vector(shock_rng, n_trials))
    systemic_shock = np.exp(-0.5 * sigma_sys**2 + sigma_sys * z)
    return SimulationDraws(loss=loss, tef=tef, counts=counts, systemic_shock=systemic_shock)


def _imputed_epss(finding: FindingCreate, priors: Priors) -> float:
    """Use the sourced PERT mode for the CVSS band when EPSS is absent."""
    if finding.epss_30d is not None:
        return float(finding.epss_30d)
    bands = priors.hazard_model.cvss_to_epss_imputation
    band = cvss_imputation_bucket(finding.cvss)
    return float(bands[band].mode)


def vulnerability_pressure(
    findings: Sequence[FindingCreate],
    priors: Priors,
) -> float:
    """Summarise open findings as a dimensionless Poisson-hazard pressure.

    The aggregate is the mean per-finding annual hazard scaled by ``log1p(n)``: adding
    many low-risk findings raises pressure slowly, while a single critical finding
    cannot dominate the scenario on its own.
    """
    open_findings = [f for f in findings if f.status == FindingStatus.OPEN]
    if not open_findings:
        return 0.0

    cfg = {"hazard_model": priors.hazard_model.model_dump()}
    hazards = []
    for finding in open_findings:
        p_annual = annualise_epss(_imputed_epss(finding, priors))
        adjusted = adjusted_probability(
            p_annual,
            finding.in_kev,
            finding.exposure.value,
            False,
            cfg,
        )
        hazards.append(hazard(adjusted))
    return float(np.mean(hazards) * math.log1p(len(hazards)))


def simulate_scenario(
    scenario: ThreatScenario,
    *,
    findings: Sequence[FindingCreate],
    priors: Priors,
    draws: SimulationDraws,
    seed: int,
    n_trials: int,
    records_held: int,
    criticality_multiplier: float,
    mitigation_factor: NDArray[np.float64] | float | None = None,
) -> ScenarioSimulation:
    """Simulate annual event counts and compound event losses for one scenario."""
    max_events = priors.simulation.max_annual_events_vectorized
    pressure = vulnerability_pressure(findings, priors)
    frequency_modifier = (
        1.0 + pressure if scenario.mode.value == "vuln_driven" else 1.0
    )

    tef_samples = _sample_tef(scenario, priors, draws.tef[scenario.id])
    lambda_annual = np.clip(
        tef_samples * frequency_modifier * draws.systemic_shock,
        0.0,
        float(max_events),
    )
    counts_float = stats.poisson.ppf(draws.counts[scenario.id], lambda_annual)
    counts = np.clip(np.rint(counts_float), 0, max_events).astype(np.int64)

    losses = sample_event_losses(
        priors.loss_magnitudes,
        records_held=records_held,
        criticality_multiplier=criticality_multiplier,
        regulatory_applicable=scenario.regulatory_applicable,
        draws=draws.loss,
        mitigation_factor=mitigation_factor,
    )
    event_mask = np.arange(max_events, dtype=np.int64)[None, :] < counts[:, None]
    annual_losses = np.sum(losses * event_mask, axis=1)

    return ScenarioSimulation(
        scenario_id=scenario.id,
        annual_losses=annual_losses,
        event_counts=counts,
        frequency_samples=lambda_annual,
        vulnerability_pressure=pressure,
        mean_annual_loss=float(np.mean(annual_losses)),
    )


def _sample_tef(
    scenario: ThreatScenario,
    priors: Priors,
    uniforms: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Sample the scenario's TEF from its own catalog PERT, or the priors fallback."""
    params = priors.threat_event_frequencies.get(scenario.name)
    if params is None:
        params = scenario.tef
    return pert(params.min, params.mode, params.max, u=uniforms)
