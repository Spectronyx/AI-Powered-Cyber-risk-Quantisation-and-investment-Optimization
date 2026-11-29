"""Distribution summaries, loss-exceedance curves and portfolio roll-ups.

Pure module: no FastAPI, SQLModel or database imports. Money is never returned as a
bare point estimate — ``summarise_distribution`` always produces all six quantiles.
"""

from collections.abc import Mapping, Sequence

import numpy as np
from numpy.typing import NDArray

from app.schemas.common import DistributionSummary
from app.schemas.snapshot import LossExceedancePoint

QUANTILES = (10.0, 50.0, 90.0, 95.0, 99.0)


def summarise_distribution(values: NDArray[np.float64]) -> DistributionSummary:
    """Summarise a simulated INR distribution as mean + p10/p50/p90/p95/p99."""
    if values.size == 0:
        raise ValueError("cannot summarise an empty loss distribution")
    p10, p50, p90, p95, p99 = (float(q) for q in np.percentile(values, QUANTILES))
    return DistributionSummary(
        mean=float(np.mean(values)),
        p10=p10,
        p50=p50,
        p90=p90,
        p95=p95,
        p99=p99,
    )


def value_at_risk(values: NDArray[np.float64], level: float) -> float:
    """Return VaR at ``level`` (for example 0.95) from simulated annual losses."""
    if not 0.0 < level < 1.0:
        raise ValueError("VaR level must lie strictly between 0 and 1")
    return float(np.quantile(values, level))


def tail_value_at_risk(values: NDArray[np.float64], level: float) -> float:
    """Return TVaR/Expected Shortfall beyond the ``level`` quantile."""
    threshold = value_at_risk(values, level)
    tail = values[values >= threshold]
    if tail.size == 0:
        return threshold
    return float(np.mean(tail))


def loss_exceedance_curve(
    values: NDArray[np.float64],
    num_points: int = 21,
) -> tuple[LossExceedancePoint, ...]:
    """Build a monotone LEC on a quantile grid; presentation resolution only."""
    if num_points < 2:
        raise ValueError("LEC requires at least two grid points")
    grid = np.percentile(values, np.linspace(0.0, 100.0, num_points))
    points: list[LossExceedancePoint] = []
    for index, loss in enumerate(grid):
        probability = 1.0 - index / (num_points - 1)
        if points and float(loss) == points[-1].loss_inr:
            continue
        points.append(
            LossExceedancePoint(
                loss_inr=float(loss),
                exceedance_probability=float(probability),
            )
        )
    return tuple(points)


def allocate_scenario_losses(
    scenario_losses: Mapping[str, NDArray[np.float64]],
    weights: Mapping[str, Mapping[str, float]],
    asset_ids: Sequence[str],
) -> dict[str, NDArray[np.float64]]:
    """Allocate each trial's scenario loss across assets by exposure weights.

    Each scenario's weights are normalised to sum to one, so the sum of all asset
    allocations equals the organisation-level scenario loss on every trial.
    """
    allocated: dict[str, NDArray[np.float64]] = {
        asset_id: np.zeros(next(iter(scenario_losses.values())).shape, dtype=np.float64)
        for asset_id in asset_ids
    }
    for scenario_id, losses in scenario_losses.items():
        scenario_weights = weights.get(scenario_id, {})
        total_weight = sum(scenario_weights.get(asset_id, 0.0) for asset_id in asset_ids)
        if total_weight <= 0.0:
            continue
        for asset_id in asset_ids:
            share = scenario_weights.get(asset_id, 0.0) / total_weight
            allocated[asset_id] = allocated[asset_id] + losses * share
    return allocated


def rollup_by_unit(
    asset_losses: Mapping[str, NDArray[np.float64]],
    asset_units: Mapping[str, str],
) -> dict[str, NDArray[np.float64]]:
    """Sum per-asset trial losses into business-unit trial losses."""
    units: dict[str, NDArray[np.float64]] = {}
    for asset_id, losses in asset_losses.items():
        unit = asset_units.get(asset_id, "unassigned")
        units[unit] = units.get(unit, np.zeros_like(losses)) + losses
    return units
