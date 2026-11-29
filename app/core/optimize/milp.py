"""Exact-in-binary MILP portfolio optimiser backed by SciPy HiGHS.

Pure module: no FastAPI or database imports. The objective is the paper-style linear
benefit surrogate minus a sourced penalty on pairwise overlap between control effects.
Overlap variables are continuous and become exact at binary selections of their parents.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import Bounds, LinearConstraint, milp

from app.core.optimize.action_model import ActionModel


@dataclass(frozen=True, slots=True)
class MilpResult:
    """Solver outcome; monetary objective values stay inside the pure optimisation core."""

    status: str
    success: bool
    selected_actions: tuple[str, ...]
    surrogate_objective_inr: float
    message: str


def _pairwise_overlap(
    model: ActionModel,
    scenario_ids: tuple[str, ...],
) -> tuple[tuple[int, int, float], ...]:
    """Return (i, j, coefficient) for every pair of actions sharing scenario benefit."""
    effects = model.effects_matrix(scenario_ids)
    pairs: list[tuple[int, int, float]] = []
    count = len(model.profiles)
    for first in range(count):
        for second in range(first + 1, count):
            coefficient = float(
                sum(
                    model.baseline_eal_inr.get(scenario_id, 0.0)
                    * values[first]
                    * values[second]
                    for scenario_id, values in effects.items()
                )
            )
            if coefficient > 0.0:
                pairs.append((first, second, coefficient))
    return tuple(pairs)


def surrogate_objective(
    model: ActionModel,
    selected: frozenset[str],
    scenario_ids: tuple[str, ...] | None = None,
) -> float:
    """Evaluate the same penalised surrogate used by the MILP for a fixed portfolio."""
    by_id = model.by_id()
    unknown = sorted(selected - set(by_id))
    if unknown:
        raise ValueError(f"unknown action ids: {unknown}")
    linear = float(sum(by_id[action_id].linear_benefit_inr for action_id in selected))
    scenarios = scenario_ids if scenario_ids is not None else tuple(model.baseline_eal_inr)
    overlap = 0.0
    for first, second, coefficient in _pairwise_overlap(model, scenarios):
        first_id = model.profiles[first].action_id
        second_id = model.profiles[second].action_id
        if first_id in selected and second_id in selected:
            overlap += coefficient
    return float(linear - model.lambda_overlap * overlap)


def solve_milp(
    model: ActionModel,
    budget_inr: float,
    effort_limit_hours: float | None = None,
) -> MilpResult:
    """Maximise the penalised benefit surrogate under budget and policy constraints."""
    if budget_inr < 0.0:
        raise ValueError("budget_inr must be non-negative")
    if effort_limit_hours is not None and effort_limit_hours < 0.0:
        raise ValueError("effort_limit_hours must be non-negative")

    action_count = len(model.profiles)
    if action_count == 0:
        return MilpResult(
            status="optimal",
            success=True,
            selected_actions=(),
            surrogate_objective_inr=0.0,
            message="No actions available; empty portfolio is optimal.",
        )

    scenario_ids = tuple(model.baseline_eal_inr)
    pairs = _pairwise_overlap(model, scenario_ids)
    total_variables = action_count + len(pairs)
    objective: NDArray[np.float64] = np.zeros(total_variables, dtype=np.float64)
    for index, profile in enumerate(model.profiles):
        objective[index] = -float(profile.linear_benefit_inr)
    for offset, (_, _, coefficient) in enumerate(pairs, start=action_count):
        objective[offset] = float(model.lambda_overlap * coefficient)

    rows: list[list[float]] = []
    lower: list[float] = []
    upper: list[float] = []

    def add_constraint(values: list[float], lb: float, ub: float) -> None:
        padded = values + [0.0] * (total_variables - len(values))
        rows.append(padded)
        lower.append(lb)
        upper.append(ub)

    add_constraint(
        [float(profile.cost_inr) for profile in model.profiles],
        float("-inf"),
        float(budget_inr),
    )
    if effort_limit_hours is not None:
        add_constraint(
            [float(profile.effort_hours) for profile in model.profiles],
            float("-inf"),
            float(effort_limit_hours),
        )

    action_index = {
        profile.action_id: index for index, profile in enumerate(model.profiles)
    }
    seen_exclusions: set[frozenset[str]] = set()
    for index, profile in enumerate(model.profiles):
        for dependency in profile.depends_on:
            dependency_index = action_index.get(dependency)
            if dependency_index is None:
                raise ValueError(f"{profile.action_id}: unknown dependency '{dependency}'")
            values = [0.0] * total_variables
            values[index] = 1.0
            values[dependency_index] = -1.0
            add_constraint(values, float("-inf"), 0.0)
        for excluded in profile.excludes:
            excluded_index = action_index.get(excluded)
            if excluded_index is None:
                raise ValueError(f"{profile.action_id}: unknown exclusion '{excluded}'")
            if excluded_index == index:
                raise ValueError(f"{profile.action_id}: cannot exclude itself")
            key = frozenset({profile.action_id, excluded})
            if key in seen_exclusions:
                continue
            seen_exclusions.add(key)
            values = [0.0] * total_variables
            values[index] = 1.0
            values[excluded_index] = 1.0
            add_constraint(values, float("-inf"), 1.0)

    for offset, (first, second, _) in enumerate(pairs, start=action_count):
        z_le_first = [0.0] * total_variables
        z_le_first[offset] = 1.0
        z_le_first[first] = -1.0
        add_constraint(z_le_first, float("-inf"), 0.0)

        z_le_second = [0.0] * total_variables
        z_le_second[offset] = 1.0
        z_le_second[second] = -1.0
        add_constraint(z_le_second, float("-inf"), 0.0)

        z_ge_both = [0.0] * total_variables
        z_ge_both[first] = 1.0
        z_ge_both[second] = 1.0
        z_ge_both[offset] = -1.0
        add_constraint(z_ge_both, float("-inf"), 1.0)

    constraint_matrix: NDArray[np.float64] = np.asarray(rows, dtype=np.float64)
    constraints = LinearConstraint(
        constraint_matrix,
        np.asarray(lower, dtype=np.float64),
        np.asarray(upper, dtype=np.float64),
    )
    integrality = np.zeros(total_variables, dtype=np.int32)
    integrality[:action_count] = 1
    result = milp(
        c=objective,
        integrality=integrality,
        bounds=Bounds(np.zeros(total_variables), np.ones(total_variables)),
        constraints=constraints,
    )

    status = "optimal" if result.success else f"failed_{int(result.status)}"
    if result.x is None:
        return MilpResult(
            status=status,
            success=False,
            selected_actions=(),
            surrogate_objective_inr=0.0,
            message=str(result.message),
        )

    solution = np.asarray(result.x, dtype=np.float64)
    selected = tuple(
        model.profiles[index].action_id
        for index in range(action_count)
        if solution[index] > 0.5
    )
    return MilpResult(
        status=status,
        success=bool(result.success),
        selected_actions=selected,
        surrogate_objective_inr=float(-result.fun) if result.fun is not None else 0.0,
        message=str(result.message),
    )
