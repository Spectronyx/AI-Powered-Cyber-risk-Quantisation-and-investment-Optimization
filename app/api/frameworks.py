"""Framework coverage and gap HTTP endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_catalog_bundle, get_framework_bundle
from app.core.catalogs import CatalogBundle
from app.core.frameworks import (
    FrameworkBundle,
    compute_framework_coverage,
    validate_framework_action_ids,
)
from app.schemas.common import InputProvenance
from app.schemas.framework import FrameworkCatalogResponse, FrameworkCoverageResponse

router = APIRouter(prefix="/api/frameworks", tags=["Frameworks"])


def _parse_actions(raw: str) -> tuple[str, ...]:
    """Split a comma-separated action list into a stable, de-duplicated tuple."""
    return tuple(sorted({item.strip() for item in raw.split(",") if item.strip()}))


@router.get("/maps", response_model=FrameworkCatalogResponse, summary="List framework maps")
def list_maps(
    bundle: FrameworkBundle = Depends(get_framework_bundle),
) -> FrameworkCatalogResponse:
    """Expose all validated public framework-to-action mappings."""
    return FrameworkCatalogResponse(
        frameworks=bundle.maps,
        input_hash=bundle.input_hash,
        input_provenance=InputProvenance.PUBLIC_PRIOR,
    )


@router.get(
    "/coverage",
    response_model=FrameworkCoverageResponse,
    summary="Compute control coverage for a selected portfolio",
)
def coverage(
    bundle: FrameworkBundle = Depends(get_framework_bundle),
    catalogs: CatalogBundle = Depends(get_catalog_bundle),
    actions: str = Query(default="", description="Comma-separated remediation action ids"),
    framework: str | None = Query(default=None, description="Optional framework file stem"),
) -> FrameworkCoverageResponse:
    """Report covered, partial and gap controls without emitting monetary values."""
    selected = _parse_actions(actions)
    known = {action.id for action in catalogs.actions}
    unknown = sorted(set(selected) - known)
    if unknown:
        raise HTTPException(status_code=422, detail=f"unknown action ids: {unknown}")
    try:
        validate_framework_action_ids(bundle, known)
        results = compute_framework_coverage(bundle, selected, framework)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return FrameworkCoverageResponse(
        selected_actions=selected,
        coverage=results,
        input_provenance=InputProvenance.PUBLIC_PRIOR,
    )
