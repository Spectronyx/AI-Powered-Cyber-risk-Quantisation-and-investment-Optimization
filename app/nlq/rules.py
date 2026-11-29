"""Deterministic, no-LLM intent parser for the natural-language query layer.

The parser only extracts intent and explicit parameters from the question. It
never estimates losses or fills missing financial values with guesses; missing
budgets fall back to the caller-supplied simulation context.
"""

import re

from pydantic import BaseModel, Field

_BUDGET_SCALED = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(crores?|cr|lakhs?|l)\b",
    re.IGNORECASE,
)
_BUDGET_SYMBOL = re.compile(r"(?:₹|rs\.?|inr)\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_ASSET_ID = re.compile(r"\bast-\d+\b", re.IGNORECASE)
_FINDING_ID = re.compile(r"\bfnd-\d+\b", re.IGNORECASE)
_SCENARIO_ID = re.compile(r"\bscen[_-][a-z0-9_-]+\b", re.IGNORECASE)
_ACTION_ID = re.compile(r"\bact_[a-z0-9_]+\b", re.IGNORECASE)
_MULTIPLIER = re.compile(r"(?:by\s+)?(\d+(?:\.\d+)?)\s*x\b", re.IGNORECASE)
_BY_NUMBER = re.compile(r"\bby\s+(\d+(?:\.\d+)?)\b", re.IGNORECASE)

_FRAMEWORK_WORDS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("nist", "csf"), "nist_csf_2"),
    (("iso", "27001"), "iso_27001_2022"),
    (("cis",), "cis_v8"),
    (("cert-in", "cert in", "certin"), "cert_in_2022"),
    (("dpdp", "digital personal data"), "dpdp_2023"),
)


class ParsedIntent(BaseModel):
    """Result of deterministic intent classification and parameter extraction."""

    intent: str = Field(min_length=1)
    arguments: dict[str, object] = Field(default_factory=dict)
    rationale: str = Field(min_length=1)


def parse_budget(text: str) -> float | None:
    """Extract an explicitly stated INR budget from free text, if present."""
    scaled = _BUDGET_SCALED.search(text)
    if scaled:
        amount = float(scaled.group(1))
        unit = scaled.group(2).lower()
        if unit.startswith("crore") or unit == "cr":
            return amount * 10_000_000.0
        return amount * 100_000.0
    symbolic = _BUDGET_SYMBOL.search(text)
    return float(symbolic.group(1)) if symbolic else None


def _explicit_multiplier(text: str) -> float | None:
    """Extract a user-stated ``Nx`` multiplier."""
    match = _MULTIPLIER.search(text)
    return float(match.group(1)) if match else None


def _criticality_delta(text: str) -> int:
    """Interpret an increase/decrease phrase as a bounded integer step."""
    by_match = _BY_NUMBER.search(text)
    magnitude = int(float(by_match.group(1))) if by_match else 1
    decreasing = any(word in text for word in ("decrease", "lower", "reduce", "downgrade"))
    return -magnitude if decreasing else magnitude


def _tef_multiplier(text: str) -> float:
    """Interpret double/halve or an explicit multiplier for scenario TEFs."""
    if "double" in text:
        return 2.0
    if "halve" in text or "half" in text:
        return 0.5
    return _explicit_multiplier(text) or 1.0


def _framework_key(text: str) -> str | None:
    """Map framework names mentioned in the question to mapping file stems."""
    for words, key in _FRAMEWORK_WORDS:
        if any(word in text for word in words):
            return key
    return None


def _what_if_arguments(text: str) -> dict[str, object]:
    """Build an explicit transformation payload from identifiers in the question."""
    transform: dict[str, object] = {"name": "nlq"}
    assets = sorted({item.lower() for item in _ASSET_ID.findall(text)})
    findings = sorted({item.lower() for item in _FINDING_ID.findall(text)})
    scenarios = sorted({item.lower() for item in _SCENARIO_ID.findall(text)})
    actions = sorted({item.lower() for item in _ACTION_ID.findall(text)})

    if assets:
        transform["criticality_delta"] = {item: _criticality_delta(text) for item in assets}
    if findings:
        if any(word in text for word in ("close", "remediate", "fix", "patch")):
            status = "remediated"
        elif "accept" in text:
            status = "accepted"
        else:
            status = "open"
        transform["finding_status"] = {item: status for item in findings}
    if scenarios:
        transform["tef_multiplier"] = {item: _tef_multiplier(text) for item in scenarios}
    if actions:
        multiplier = _explicit_multiplier(text)
        if multiplier is not None:
            transform["action_effect_multiplier"] = {item: multiplier for item in actions}

    arguments: dict[str, object] = {"transform": transform}
    budget = parse_budget(text)
    if budget is not None:
        arguments["budget_inr"] = budget
    return arguments


def parse_question(question: str) -> ParsedIntent:
    """Classify one question into an auditable intent plus explicit parameters."""
    text = question.strip().lower()
    if not text:
        raise ValueError("question must not be empty")

    if any(word in text for word in ("help", "what can you do", "capabilities")):
        return ParsedIntent(intent="help", rationale="help keyword detected")

    if any(
        phrase in text
        for phrase in ("what if", "suppose", "if we", "if the", "scenario where")
    ):
        return ParsedIntent(
            intent="what_if",
            arguments=_what_if_arguments(text),
            rationale="explicit what-if phrasing detected",
        )

    framework = _framework_key(text)
    if framework is not None and any(
        word in text for word in ("framework", "control", "coverage", "gap", "compliance")
    ):
        framework_arguments: dict[str, object] = {"framework": framework}
        actions = sorted({item.lower() for item in _ACTION_ID.findall(text)})
        if actions:
            framework_arguments["actions"] = actions
        return ParsedIntent(
            intent="framework_coverage",
            arguments=framework_arguments,
            rationale="named framework and coverage intent detected",
        )

    if "compare" in text:
        return ParsedIntent(intent="compare", rationale="compare keyword detected")

    if any(word in text for word in ("frontier", "knee", "budget curve", "efficient curve")):
        arguments: dict[str, object] = {}
        budget = parse_budget(text)
        if budget is not None:
            arguments["budget_inr"] = budget
        return ParsedIntent(
            intent="frontier", arguments=arguments, rationale="frontier keyword detected"
        )

    if any(
        word in text
        for word in ("recommend", "fund", "optimize", "optimise", "invest", "allocate")
    ):
        arguments = {}
        budget = parse_budget(text)
        if budget is not None:
            arguments["budget_inr"] = budget
        return ParsedIntent(
            intent="recommendation",
            arguments=arguments,
            rationale="portfolio-selection intent detected",
        )

    if any(word in text for word in ("action", "control", "mitigation")):
        return ParsedIntent(intent="actions", rationale="action catalogue intent detected")

    if any(word in text for word in ("scenario", "threat", "hazard")):
        return ParsedIntent(intent="scenarios", rationale="scenario catalogue intent detected")

    if any(word in text for word in ("asset", "inventory", "business unit")):
        return ParsedIntent(intent="assets", rationale="asset inventory intent detected")

    return ParsedIntent(intent="risk_summary", rationale="defaulted to annual-loss distribution")
