"""Tests for deterministic NLQ parsing and numeric-quotation validation."""

from app.nlq import parse_budget, parse_question, validate_numeric_quoting


def test_parse_budget_supports_inr_scales() -> None:
    assert parse_budget("fund this at ₹1.5 crore") == 15_000_000.0
    assert parse_budget("budget 50 lakh") == 5_000_000.0
    assert parse_budget("no budget mentioned") is None


def test_parse_question_routes_intents_and_explicit_parameters() -> None:
    recommendation = parse_question("what should we fund at budget 1 crore")
    assert recommendation.intent == "recommendation"
    assert recommendation.arguments["budget_inr"] == 10_000_000.0

    what_if = parse_question("what if ast-0001 criticality increases by 2")
    assert what_if.intent == "what_if"
    transform = what_if.arguments["transform"]
    assert transform["criticality_delta"] == {"ast-0001": 2}  # type: ignore[index]

    framework = parse_question("show NIST framework gaps")
    assert framework.intent == "framework_coverage"
    assert framework.arguments["framework"] == "nist_csf_2"


def test_numeric_validation_only_accepts_quoted_tokens() -> None:
    quotes = ["annual loss mean ₹4.82 Cr", "annual loss p99 ₹90.1 Cr"]

    valid, _ = validate_numeric_quoting("annual loss mean ₹4.82 Cr", quotes)
    invalid, detail = validate_numeric_quoting("annual loss mean ₹9.99 Cr", quotes)

    assert valid is True
    assert invalid is False
    assert "9.99" in detail
