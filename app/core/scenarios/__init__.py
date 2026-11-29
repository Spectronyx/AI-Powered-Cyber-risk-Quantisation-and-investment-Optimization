"""Pure scenario what-if core (no FastAPI or database imports)."""

from app.core.scenarios.whatif import TransformedState, apply_what_if

__all__ = ["TransformedState", "apply_what_if"]
