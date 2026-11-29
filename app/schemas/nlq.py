"""Audited natural-language query contracts.

The language layer never invents monetary values: every answer is derived from
deterministic tool results and validated against the numeric tokens in those results.
"""

from pydantic import BaseModel, Field

from app.schemas.common import InputProvenance, ProvenanceMixin


class NLQRequest(BaseModel):
    """Question plus the simulation parameters used by any invoked tool."""

    question: str = Field(min_length=1)
    input_provenance: InputProvenance = InputProvenance.SYNTHETIC
    budget_inr: float | None = Field(default=None, ge=0.0)
    n_trials: int = Field(default=1000, ge=1, le=50_000)
    seed: int = 42
    use_llm: bool = False


class NLQToolCall(BaseModel):
    """One deterministic tool invocation made while answering a question."""

    name: str = Field(min_length=1)
    arguments: dict[str, object]


class NLQResponse(ProvenanceMixin):
    """Answer with its complete tool audit trail and numeric-validation result."""

    question: str
    intent: str
    answer: str
    tool_calls: tuple[NLQToolCall, ...]
    tool_results: tuple[dict[str, object], ...]
    numbers_quoted_from_tools: bool
    llm_used: bool
    validation_detail: str
