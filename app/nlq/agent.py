"""Tool-first natural-language answering with numeric-quotation validation.

The optional LLM may only paraphrase deterministic tool output. Every numeric
token in the final answer must also appear in the tool-generated quote set;
otherwise the deterministic answer is used instead. The LLM never computes or
invents monetary values.
"""

import re

from sqlmodel import Session

from app.api.analysis import default_budget
from app.api.deps import get_catalog_bundle, get_framework_bundle
from app.config import settings
from app.core.catalogs import CatalogBundle
from app.core.frameworks import FrameworkBundle
from app.nlq.rules import ParsedIntent, parse_question
from app.nlq.tools import ToolContext, dispatch_tool
from app.schemas.nlq import NLQRequest, NLQResponse, NLQToolCall

_NUMBER_TOKEN = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
_INTENT_TO_TOOL: dict[str, str] = {
    "risk_summary": "risk_summary",
    "recommendation": "recommendation",
    "frontier": "frontier",
    "compare": "compare",
    "what_if": "what_if",
    "framework_coverage": "framework_coverage",
    "actions": "actions",
    "scenarios": "scenarios",
    "assets": "assets",
}
_INTENT_LEADS: dict[str, str] = {
    "risk_summary": "Baseline annual loss distribution:",
    "recommendation": "MILP recommendation on shared Monte Carlo draws:",
    "frontier": "Budget frontier at the detected knee:",
    "compare": "Best strategy by mean net benefit:",
    "what_if": "Paired baseline-versus-edited distributions:",
    "framework_coverage": "Framework control coverage:",
    "actions": "Available remediation actions:",
    "scenarios": "Threat scenario catalogue:",
    "assets": "Asset inventory:",
}
_HELP_ANSWER = (
    "I can quote annual-loss distributions, portfolio recommendations, budget frontiers, "
    "strategy comparisons, what-if reruns, framework coverage, scenarios and assets. "
    "Ask a question such as: recommend funding at a stated budget, or show NIST gaps."
)


def numeric_tokens(text: str) -> set[str]:
    """Extract normalised numeric tokens from a string for quotation validation."""
    return {match.replace(",", "") for match in _NUMBER_TOKEN.findall(text)}


def validate_numeric_quoting(answer: str, quotes: list[str]) -> tuple[bool, str]:
    """Reject any numeric token in ``answer`` that is absent from tool quotes."""
    allowed = set()
    for quote in quotes:
        allowed.update(numeric_tokens(quote))
    extra = sorted(numeric_tokens(answer) - allowed)
    if extra:
        return False, f"answer contained numbers not quoted by tools: {extra}"
    return True, "all numeric tokens were quoted from deterministic tool output"


def _tool_arguments(
    parsed: ParsedIntent,
    request: NLQRequest,
    budget: float,
) -> dict[str, object]:
    """Combine parsed parameters with deterministic simulation defaults."""
    arguments: dict[str, object] = dict(parsed.arguments)
    arguments.setdefault("budget_inr", budget)
    arguments.setdefault("n_trials", request.n_trials)
    arguments.setdefault("seed", request.seed)
    return arguments


def _deterministic_answer(parsed: ParsedIntent, quotes: list[str]) -> str:
    """Build an answer solely from exact tool-provided quote strings."""
    lead = _INTENT_LEADS.get(parsed.intent, "Tool output:")
    if not quotes:
        return f"{lead} no quoted values were produced."
    return f"{lead} " + "; ".join(quotes) + "."


def _optional_llm_answer(
    question: str,
    parsed: ParsedIntent,
    quotes: list[str],
    request: NLQRequest,
) -> str | None:
    """Ask an optional LLM to paraphrase, never to compute, the quoted tool output."""
    if not request.use_llm or not settings.anthropic_api_key:
        return None
    try:
        import anthropic
    except ImportError:
        return None

    prompt = (
        "You are explaining deterministic risk-analysis tool output. "
        "Do not calculate, estimate or introduce any number that is not in the quoted output. "
        "Do not mention rupee figures except by copying the quoted strings exactly. "
        f"Question: {question}\nIntent: {parsed.intent}\nQuoted tool output: {quotes}\n"
    )
    try:
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        message = client.messages.create(
            model=settings.anthropic_model,
            max_tokens=settings.llm_max_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception:
        return None
    pieces: list[str] = []
    for block in message.content:
        text = getattr(block, "text", None)
        if isinstance(text, str):
            pieces.append(text)
    return " ".join(pieces).strip() or None


def answer_question(
    request: NLQRequest,
    session: Session,
    catalogs: CatalogBundle | None = None,
    frameworks: FrameworkBundle | None = None,
) -> NLQResponse:
    """Parse, execute one deterministic tool, validate and return an audited answer."""
    parsed = parse_question(request.question)
    active_catalogs = catalogs if catalogs is not None else get_catalog_bundle()
    active_frameworks = frameworks if frameworks is not None else get_framework_bundle()

    if parsed.intent == "help":
        valid, detail = validate_numeric_quoting(_HELP_ANSWER, [])
        return NLQResponse(
            question=request.question,
            intent=parsed.intent,
            answer=_HELP_ANSWER,
            tool_calls=(),
            tool_results=(),
            numbers_quoted_from_tools=valid,
            llm_used=False,
            validation_detail=detail,
            input_provenance=request.input_provenance,
        )

    tool_name = _INTENT_TO_TOOL[parsed.intent]
    budget_value = parsed.arguments.get(
        "budget_inr", request.budget_inr or default_budget(active_catalogs)
    )
    budget = float(budget_value) if isinstance(budget_value, (int, float)) else 0.0
    arguments = _tool_arguments(parsed, request, budget)
    context = ToolContext(
        session=session,
        catalogs=active_catalogs,
        frameworks=active_frameworks,
        n_trials=request.n_trials,
        seed=request.seed,
        budget_inr=budget,
        provenance=request.input_provenance,
    )

    try:
        tool_result = dispatch_tool(tool_name, arguments, context)
    except (ValueError, KeyError) as exc:
        error_answer = f"Tool execution failed: {exc}"
        return NLQResponse(
            question=request.question,
            intent=parsed.intent,
            answer=error_answer,
            tool_calls=(NLQToolCall(name=tool_name, arguments=arguments),),
            tool_results=(),
            numbers_quoted_from_tools=False,
            llm_used=False,
            validation_detail=f"tool execution failed before numeric validation: {exc}",
            input_provenance=request.input_provenance,
        )

    quote_value = tool_result.get("quotes", [])
    quotes = (
        [str(item) for item in quote_value]
        if isinstance(quote_value, (list, tuple))
        else []
    )
    deterministic_answer = _deterministic_answer(parsed, quotes)
    answer = deterministic_answer
    llm_used = False
    llm_answer = _optional_llm_answer(request.question, parsed, quotes, request)
    if llm_answer is not None:
        llm_used = True
        llm_valid, llm_detail = validate_numeric_quoting(llm_answer, quotes)
        if llm_valid:
            answer = llm_answer
            valid, detail = True, llm_detail
        else:
            valid, detail = validate_numeric_quoting(deterministic_answer, quotes)
            detail = f"{llm_detail}; deterministic answer substituted. {detail}"
    else:
        valid, detail = validate_numeric_quoting(deterministic_answer, quotes)

    return NLQResponse(
        question=request.question,
        intent=parsed.intent,
        answer=answer,
        tool_calls=(NLQToolCall(name=tool_name, arguments=arguments),),
        tool_results=(tool_result,),
        numbers_quoted_from_tools=valid,
        llm_used=llm_used,
        validation_detail=detail,
        input_provenance=request.input_provenance,
    )
