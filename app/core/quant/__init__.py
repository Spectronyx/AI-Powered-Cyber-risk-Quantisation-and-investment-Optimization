"""Pure FAIR-style quantification core (no FastAPI or database imports)."""

from app.core.quant.aggregate import (
    allocate_scenario_losses,
    loss_exceedance_curve,
    rollup_by_unit,
    summarise_distribution,
    tail_value_at_risk,
    value_at_risk,
)
from app.core.quant.cache import CacheStats, ScenarioSampleCache
from app.core.quant.engine import (
    QuantificationRequest,
    QuantificationResult,
    run_quantification,
)
from app.core.quant.loss_model import LossDraws, make_loss_draws, sample_event_losses
from app.core.quant.scenario_sim import (
    ScenarioSimulation,
    SimulationDraws,
    make_simulation_draws,
    simulate_scenario,
    vulnerability_pressure,
)

__all__ = [
    "CacheStats",
    "LossDraws",
    "QuantificationRequest",
    "QuantificationResult",
    "ScenarioSampleCache",
    "ScenarioSimulation",
    "SimulationDraws",
    "allocate_scenario_losses",
    "loss_exceedance_curve",
    "make_loss_draws",
    "make_simulation_draws",
    "rollup_by_unit",
    "run_quantification",
    "sample_event_losses",
    "simulate_scenario",
    "summarise_distribution",
    "tail_value_at_risk",
    "value_at_risk",
    "vulnerability_pressure",
]
