"""Pure framework-coverage core (no FastAPI or database imports)."""

from app.core.frameworks.mapper import (
    FrameworkBundle,
    compute_framework_coverage,
    coverage_for_map,
    load_framework_maps,
    validate_framework_action_ids,
)

__all__ = [
    "FrameworkBundle",
    "compute_framework_coverage",
    "coverage_for_map",
    "load_framework_maps",
    "validate_framework_action_ids",
]
