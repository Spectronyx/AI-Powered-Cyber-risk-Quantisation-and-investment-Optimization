"""Vectorised per-event loss-magnitude sampling for FAIR-style simulation.

Pure module: no FastAPI, SQLModel or database imports. Every severity assumption comes
from ``Priors``; uniform draws are supplied explicitly so that baseline and mitigated
runs use exactly the same random numbers (Common Random Numbers).
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.core.distributions import lognormal_from_ci, pert
from app.core.rng import generate_uniform_matrix
from app.schemas.priors import LossMagnitudes

FIELDS = (
    "incident_response",
    "recovery",
    "legal_per_record",
    "reputation_amount",
    "reputation_event",
    "regulatory_amount",
    "regulatory_event",
)


@dataclass(frozen=True, slots=True)
class LossDraws:
    """One uniform vector per loss component, shaped ``(n_trials, max_events)``."""

    incident_response: NDArray[np.float64]
    recovery: NDArray[np.float64]
    legal_per_record: NDArray[np.float64]
    reputation_amount: NDArray[np.float64]
    reputation_event: NDArray[np.float64]
    regulatory_amount: NDArray[np.float64]
    regulatory_event: NDArray[np.float64]


def make_loss_draws(
    shape: tuple[int, int],
    rng: np.random.Generator,
) -> LossDraws:
    """Draw all component uniforms in one call; ordering is fixed and deterministic."""
    uniforms = generate_uniform_matrix(rng, (len(FIELDS), *shape))
    by_field = {name: uniforms[index] for index, name in enumerate(FIELDS)}
    return LossDraws(**by_field)


def _bernoulli_amount(
    event_uniforms: NDArray[np.float64],
    probability: float,
    amount_uniforms: NDArray[np.float64],
    p5: float,
    p95: float,
) -> NDArray[np.float64]:
    """Sample a lognormal amount, gated by a Bernoulli event indicator."""
    _, _, amounts = lognormal_from_ci(p5=p5, p95=p95, u=amount_uniforms)
    return np.where(event_uniforms < probability, amounts, 0.0)


def sample_event_losses(
    magnitudes: LossMagnitudes,
    *,
    records_held: int,
    criticality_multiplier: float,
    regulatory_applicable: bool,
    draws: LossDraws,
    mitigation_factor: NDArray[np.float64] | float | None = None,
) -> NDArray[np.float64]:
    """Return per-event INR losses with the same shape as the supplied draws.

    The per-event cap is applied *before* the criticality multiplier so that the cap
    is a property of the loss event itself, not of the asset it strikes.
    """
    incident = pert(
        magnitudes.incident_response_cost.min,
        magnitudes.incident_response_cost.mode,
        magnitudes.incident_response_cost.max,
        u=draws.incident_response,
    )
    recovery = pert(
        magnitudes.recovery_replacement_cost.min,
        magnitudes.recovery_replacement_cost.mode,
        magnitudes.recovery_replacement_cost.max,
        u=draws.recovery,
    )
    legal = pert(
        magnitudes.legal_and_notification.per_record_min,
        magnitudes.legal_and_notification.per_record_mode,
        magnitudes.legal_and_notification.per_record_max,
        u=draws.legal_per_record,
    ) * max(0, records_held)

    reputation = _bernoulli_amount(
        draws.reputation_event,
        magnitudes.reputation_damage.probability_p_secondary,
        draws.reputation_amount,
        magnitudes.reputation_damage.p5,
        magnitudes.reputation_damage.p95,
    )

    if regulatory_applicable:
        regulatory = _bernoulli_amount(
            draws.regulatory_event,
            magnitudes.regulatory_penalties.probability_p_reg,
            draws.regulatory_amount,
            magnitudes.regulatory_penalties.p5,
            magnitudes.regulatory_penalties.p95,
        )
        regulatory = np.minimum(regulatory, magnitudes.regulatory_penalties.statutory_cap)
    else:
        regulatory = np.zeros_like(incident)

    total = incident + recovery + legal + reputation + regulatory
    capped = np.minimum(total, magnitudes.per_event_loss_cap)
    losses = capped * float(criticality_multiplier)

    if mitigation_factor is not None:
        factor = np.clip(np.asarray(mitigation_factor, dtype=np.float64), 0.0, 1.0)
        losses = losses * factor
    return losses
