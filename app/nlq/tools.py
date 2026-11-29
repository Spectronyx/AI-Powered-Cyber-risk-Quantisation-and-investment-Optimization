"""Deterministic tool layer for natural-language queries.

Every tool calls the same pure engines used by the HTTP APIs and returns only
 Distribution summaries plus provenance. A ``quotes`` list carries the exact
formatted strings that the language layer is allowed to reuse.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sqlmodel import Session

from app.api.analysis import (
    ANALYSIS_CACHE,
    ModelInputs,
    load_model_inputs,
    make_request,
    run_baseline,
)
from app.api.scenario_service import run_what_if_analysis
from app.core.catalogs import CatalogBundle
from app.core.frameworks import (
    FrameworkBundle,
    compute_framework_coverage,
    validate_framework_action_ids,
)
from app.core.money import format_inr
from app.core.optimize import (
    budget_frontier,
    build_action_model,
    compare_strategies,
    cost_samples,
    evaluate_portfolio,
    solve_milp,
)
from app.core.quant import summarise_distribution
from app.schemas.common import DEFAULT_ASSUMPTION_WARNING, DistributionSummary, InputProvenance
from app.schemas.whatif import WhatIfRequest

TOOL_NAMES: tuple[str, ...] = (
    "risk_summary",
    "actions",
    "scenarios",
    "assets",
    "recommendation",
    "frontier",
    "compare",
    "framework_coverage",
    "what_if",
)


@dataclass(frozen=True, slots=True)
class ToolContext:
    """Everything a tool needs to reproduce an HTTP-equivalent analysis."""

    session: Session
    catalogs: CatalogBundle
    frameworks: FrameworkBundle
    n_trials: int
    seed: int
    budget_inr: float
    provenance: InputProvenance


def tool_schemas() -> tuple[dict[str, object], ...]:
    """Advertise the deterministic tool surface to optional LLM callers."""
    return tuple({"name": name, "parameters": {}} for name in TOOL_NAMES)


def distribution_quotes(summary: DistributionSummary, label: str) -> list[str]:
    """Convert one distribution into exact reusable quoted strings."""
    return [
        f"{label} mean {format_inr(summary.mean)}",
        f"{label} p10 {format_inr(summary.p10)}",
        f"{label} p50 {format_inr(summary.p50)}",
        f"{label} p90 {format_inr(summary.p90)}",
        f"{label} p95 {format_inr(summary.p95)}",
        f"{label} p99 {format_inr(summary.p99)}",
    ]


def _result(payload: Mapping[str, object], quotes: Sequence[str]) -> dict[str, object]:
    """Attach mandatory provenance and the allowed quote set to a tool result."""
    return {
        **dict(payload),
        "quotes": list(quotes),
        "input_provenance": ctx_provenance(payload),
        "assumption_warning": DEFAULT_ASSUMPTION_WARNING,
    }


def ctx_provenance(payload: Mapping[str, object]) -> InputProvenance:
    """Read provenance from a payload, falling back to synthetic for catalogue-only tools."""
    value = payload.get("input_provenance", InputProvenance.SYNTHETIC)
    return value if isinstance(value, InputProvenance) else InputProvenance.SYNTHETIC


def _require_assets(inputs: ModelInputs) -> None:
    """Fail clearly when the database has not been seeded."""
    if not inputs.assets:
        raise ValueError("No assets in the database; run `make seed` first.")


def _risk_summary(context: ToolContext) -> dict[str, object]:
    inputs = load_model_inputs(context.session)
    _require_assets(inputs)
    baseline = run_baseline(
        context.catalogs, inputs, context.seed, context.n_trials, context.provenance
    )
    summary = baseline.snapshot.org_ale_summary
    return _result(
        {
            "org_ale_summary": summary.model_dump(mode="json"),
            "input_provenance": context.provenance,
        },
        distribution_quotes(summary, "annual loss"),
    )


def _actions(context: ToolContext) -> dict[str, object]:
    inputs = load_model_inputs(context.session)
    _require_assets(inputs)
    baseline = run_baseline(
        context.catalogs, inputs, context.seed, context.n_trials, context.provenance
    )
    model = build_action_model(
        context.catalogs, baseline, inputs.assets, inputs.findings, inputs.posture
    )
    actions: list[dict[str, object]] = []
    for profile in model.profiles:
        cost = cost_samples(
            context.catalogs, frozenset({profile.action_id}), context.seed, context.n_trials
        )
        actions.append(
            {
                "id": profile.action_id,
                "name": profile.name,
                "cost_summary": summarise_distribution(cost).model_dump(mode="json"),
                "effects": dict(sorted(profile.effects.items())),
            }
        )
    quotes = [f"actions {len(actions)}"]
    return _result(
        {"actions": actions, "input_provenance": context.provenance}, quotes
    )


def _scenarios(context: ToolContext) -> dict[str, object]:
    scenarios = [scenario.model_dump(mode="json") for scenario in context.catalogs.scenarios]
    return _result(
        {"scenarios": scenarios, "input_provenance": InputProvenance.PUBLIC_PRIOR},
        [f"scenarios {len(scenarios)}", *(item["id"] for item in scenarios)],
    )


def _assets(context: ToolContext) -> dict[str, object]:
    inputs = load_model_inputs(context.session)
    units = sorted({asset.business_unit for asset in inputs.assets})
    return _result(
        {
            "total_assets": len(inputs.assets),
            "business_units": units,
            "input_provenance": context.provenance,
        },
        [f"total assets {len(inputs.assets)}", f"business units {len(units)}"],
    )


def _recommendation(context: ToolContext) -> dict[str, object]:
    inputs = load_model_inputs(context.session)
    _require_assets(inputs)
    baseline = run_baseline(
        context.catalogs, inputs, context.seed, context.n_trials, context.provenance
    )
    model = build_action_model(
        context.catalogs, baseline, inputs.assets, inputs.findings, inputs.posture
    )
    solved = solve_milp(model, context.budget_inr)
    request = make_request(
        context.catalogs,
        inputs.assets,
        inputs.findings,
        context.seed,
        context.n_trials,
        context.provenance,
    )
    evaluation = evaluate_portfolio(
        context.catalogs,
        request,
        baseline,
        model,
        "nlq_milp",
        solved.selected_actions,
        context.seed,
        ANALYSIS_CACHE,
    )
    quotes = [f"actions {len(solved.selected_actions)}"]
    quotes.extend(
        distribution_quotes(evaluation.residual_ale_summary, "residual annual loss")
    )
    return _result(
        {
            "status": solved.status,
            "selected_actions": solved.selected_actions,
            "cost_summary": evaluation.cost_summary.model_dump(mode="json"),
            "benefit_summary": evaluation.benefit_summary.model_dump(mode="json"),
            "net_benefit_summary": evaluation.net_benefit_summary.model_dump(mode="json"),
            "residual_ale_summary": evaluation.residual_ale_summary.model_dump(mode="json"),
            "input_provenance": context.provenance,
        },
        quotes,
    )


def _frontier(context: ToolContext) -> dict[str, object]:
    inputs = load_model_inputs(context.session)
    _require_assets(inputs)
    baseline = run_baseline(
        context.catalogs, inputs, context.seed, context.n_trials, context.provenance
    )
    model = build_action_model(
        context.catalogs, baseline, inputs.assets, inputs.findings, inputs.posture
    )
    points = budget_frontier(model, context.budget_inr)
    request = make_request(
        context.catalogs,
        inputs.assets,
        inputs.findings,
        context.seed,
        context.n_trials,
        context.provenance,
    )
    knee = next((point for point in points if point.is_knee), points[0])
    knee_evaluation = evaluate_portfolio(
        context.catalogs,
        request,
        baseline,
        model,
        "nlq_frontier",
        knee.selected_actions,
        context.seed,
        ANALYSIS_CACHE,
    )
    payload_points: list[dict[str, object]] = []
    for point in points:
        evaluation = evaluate_portfolio(
            context.catalogs,
            request,
            baseline,
            model,
            "nlq_frontier",
            point.selected_actions,
            context.seed,
            ANALYSIS_CACHE,
        )
        payload_points.append(
            {
                "budget_inr": point.budget_inr,
                "selected_actions": point.selected_actions,
                "is_knee": point.is_knee,
                "residual_ale_summary": evaluation.residual_ale_summary.model_dump(mode="json"),
            }
        )
    quotes = [f"points {len(points)}"]
    quotes.extend(distribution_quotes(knee_evaluation.residual_ale_summary, "knee residual"))
    return _result(
        {"points": payload_points, "input_provenance": context.provenance}, quotes
    )


def _compare(context: ToolContext) -> dict[str, object]:
    inputs = load_model_inputs(context.session)
    _require_assets(inputs)
    baseline = run_baseline(
        context.catalogs, inputs, context.seed, context.n_trials, context.provenance
    )
    model = build_action_model(
        context.catalogs, baseline, inputs.assets, inputs.findings, inputs.posture
    )
    request = make_request(
        context.catalogs,
        inputs.assets,
        inputs.findings,
        context.seed,
        context.n_trials,
        context.provenance,
    )
    evaluations = compare_strategies(
        context.catalogs,
        model,
        request,
        baseline,
        context.budget_inr,
        None,
        ANALYSIS_CACHE,
        False,
    )
    best = max(evaluations, key=lambda item: item.net_benefit_summary.mean)
    quotes = [f"strategies {len(evaluations)}", f"best {best.strategy}"]
    quotes.extend(
        distribution_quotes(best.net_benefit_summary, f"{best.strategy} net benefit")
    )
    return _result(
        {
            "strategies": [
                {
                    "strategy": item.strategy,
                    "action_ids": item.action_ids,
                    "net_benefit_summary": item.net_benefit_summary.model_dump(mode="json"),
                }
                for item in evaluations
            ],
            "best_strategy_by_mean_net_benefit": best.strategy,
            "input_provenance": context.provenance,
        },
        quotes,
    )


def _framework_coverage(
    context: ToolContext,
    arguments: Mapping[str, object],
) -> dict[str, object]:
    validate_framework_action_ids(
        context.frameworks, {action.id for action in context.catalogs.actions}
    )
    actions = arguments.get("actions", ())
    selected = (
        tuple(sorted(str(item) for item in actions))
        if isinstance(actions, Sequence) and not isinstance(actions, str)
        else ()
    )
    key_value = arguments.get("framework")
    key = str(key_value) if key_value is not None else None
    coverage = compute_framework_coverage(context.frameworks, selected, key)
    total = sum(item.total_controls for item in coverage)
    gaps = sum(item.gap_controls for item in coverage)
    return _result(
        {
            "coverage": [item.model_dump(mode="json") for item in coverage],
            "input_provenance": InputProvenance.PUBLIC_PRIOR,
        },
        [f"controls {total}", f"gaps {gaps}"],
    )


def _what_if(context: ToolContext, arguments: Mapping[str, object]) -> dict[str, object]:
    raw_transform = arguments.get("transform", {})
    transform = dict(raw_transform) if isinstance(raw_transform, Mapping) else {}
    budget_value = arguments.get("budget_inr", context.budget_inr)
    budget = float(budget_value) if isinstance(budget_value, (int, float)) else context.budget_inr
    payload = WhatIfRequest.model_validate(
        {
            **transform,
            "n_trials": context.n_trials,
            "seed": context.seed,
            "budget_inr": budget,
            "input_provenance": context.provenance,
        }
    )
    response = run_what_if_analysis(context.session, context.catalogs, payload)
    quotes = distribution_quotes(response.delta_ale_summary, "delta annual loss")
    return _result(response.model_dump(mode="json"), quotes)


def dispatch_tool(
    name: str,
    arguments: Mapping[str, object],
    context: ToolContext,
) -> dict[str, object]:
    """Execute one named deterministic tool and return its provenance-bearing result."""
    if name == "risk_summary":
        return _risk_summary(context)
    if name == "actions":
        return _actions(context)
    if name == "scenarios":
        return _scenarios(context)
    if name == "assets":
        return _assets(context)
    if name == "recommendation":
        return _recommendation(context)
    if name == "frontier":
        return _frontier(context)
    if name == "compare":
        return _compare(context)
    if name == "framework_coverage":
        return _framework_coverage(context, arguments)
    if name == "what_if":
        return _what_if(context, arguments)
    raise ValueError(f"unknown tool: {name}")


def empty_result(quotes: Sequence[str]) -> dict[str, object]:
    """Return a provenance-bearing result for help and fallback responses."""
    return _result({}, quotes)
