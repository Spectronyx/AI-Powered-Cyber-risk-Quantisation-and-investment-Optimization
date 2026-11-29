"""Budget frontier sweep and geometric knee detection."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.core.optimize.action_model import ActionModel
from app.core.optimize.milp import solve_milp


@dataclass(frozen=True, slots=True)
class FrontierPoint:
    """One analytically solved point on the budget frontier."""

    budget_inr: float
    selected_actions: tuple[str, ...]
    status: str
    surrogate_objective_inr: float
    knee_distance: float
    is_knee: bool


def _knee_distances(
    budgets: NDArray[np.float64],
    objectives: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Perpendicular distance of each normalised point from the endpoint chord."""
    budget_span = float(budgets[-1] - budgets[0])
    objective_span = float(objectives[-1] - objectives[0])
    if budget_span <= 0.0 or objective_span <= 0.0:
        return np.zeros_like(budgets)
    x = (budgets - budgets[0]) / budget_span
    y = (objectives - objectives[0]) / objective_span
    dx = float(x[-1] - x[0])
    dy = float(y[-1] - y[0])
    chord_length = float(np.hypot(dx, dy))
    if chord_length <= 0.0:
        return np.zeros_like(budgets)
    cross: NDArray[np.float64] = np.abs(
        dy * x - dx * y + x[-1] * y[0] - y[-1] * x[0]
    )
    distances: NDArray[np.float64] = cross / chord_length
    return distances


def budget_frontier(
    model: ActionModel,
    max_budget_inr: float,
    points: int | None = None,
    effort_limit_hours: float | None = None,
) -> tuple[FrontierPoint, ...]:
    """Solve one MILP per budget and flag the point farthest above the endpoint chord."""
    if max_budget_inr < 0.0:
        raise ValueError("max_budget_inr must be non-negative")
    n_points = len(model.profiles) + 1 if points is None else points
    if n_points < 2:
        raise ValueError("frontier requires at least two points")
    budgets = np.linspace(0.0, float(max_budget_inr), n_points, dtype=np.float64)
    solutions = [
        solve_milp(model, float(budget), effort_limit_hours) for budget in budgets
    ]
    objectives = np.asarray(
        [solution.surrogate_objective_inr for solution in solutions], dtype=np.float64
    )
    distances = _knee_distances(budgets, objectives)
    knee_index = int(np.argmax(distances)) if float(np.max(distances)) > 0.0 else -1

    return tuple(
        FrontierPoint(
            budget_inr=float(budget),
            selected_actions=solution.selected_actions,
            status=solution.status,
            surrogate_objective_inr=solution.surrogate_objective_inr,
            knee_distance=float(distance),
            is_knee=index == knee_index,
        )
        for index, (budget, solution, distance) in enumerate(
            zip(budgets, solutions, distances, strict=True)
        )
    )
