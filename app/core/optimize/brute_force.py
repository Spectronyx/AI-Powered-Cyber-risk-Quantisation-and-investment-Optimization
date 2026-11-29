"""Exhaustive portfolio search used to validate the MILP on small catalogs."""

from dataclasses import dataclass
from itertools import combinations

from app.core.optimize.action_model import ActionModel, is_feasible
from app.core.optimize.milp import surrogate_objective

MAX_ACTIONS = 20


@dataclass(frozen=True, slots=True)
class BruteForceResult:
    """Best feasible portfolio found by enumeration."""

    selected_actions: tuple[str, ...]
    surrogate_objective_inr: float
    portfolios_evaluated: int


def brute_force_optimum(
    model: ActionModel,
    budget_inr: float,
    effort_limit_hours: float | None = None,
) -> BruteForceResult:
    """Enumerate every feasible subset for at most ``MAX_ACTIONS`` actions."""
    count = len(model.profiles)
    if count > MAX_ACTIONS:
        raise ValueError(
            f"brute force supports at most {MAX_ACTIONS} actions; got {count}"
        )
    best_actions: tuple[str, ...] = ()
    best_objective = 0.0
    evaluated = 0

    for size in range(count + 1):
        for indices in combinations(range(count), size):
            selected = frozenset(model.profiles[index].action_id for index in indices)
            if not is_feasible(model, selected, budget_inr, effort_limit_hours):
                continue
            evaluated += 1
            objective = surrogate_objective(model, selected)
            if objective > best_objective:
                best_objective = objective
                best_actions = tuple(sorted(selected))

    return BruteForceResult(
        selected_actions=best_actions,
        surrogate_objective_inr=best_objective,
        portfolios_evaluated=evaluated,
    )
