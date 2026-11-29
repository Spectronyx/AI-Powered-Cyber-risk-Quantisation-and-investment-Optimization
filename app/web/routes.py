"""Server-rendered dashboard routes."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session

from app.api.analysis import load_model_inputs
from app.api.deps import get_session
from app.config import settings

router = APIRouter(tags=["Dashboards"])
templates = Jinja2Templates(directory=Path(settings.base_dir) / "app" / "web" / "templates")


def _context(page: str) -> dict[str, object]:
    """Shared template context, including the permanent honesty banner switch."""
    return {
        "page": page,
        "seed": settings.seed,
        "n_trials": settings.n_trials,
        "show_banner": True,
    }


def _render(request: Request, page: str, template_name: str) -> HTMLResponse:
    """Render one dashboard page with the shared configuration."""
    return templates.TemplateResponse(
        request=request,
        name=template_name,
        context=_context(page),
    )


@router.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """Send visitors to the executive dashboard."""
    return RedirectResponse(url="/dashboards/executive", status_code=307)


@router.get("/dashboards/executive", response_class=HTMLResponse)
def executive(request: Request) -> HTMLResponse:
    """Executive ALE and loss-exceedance dashboard."""
    return _render(request, "executive", "executive.html")


@router.get("/dashboards/optimizer", response_class=HTMLResponse)
def optimizer(request: Request) -> HTMLResponse:
    """Portfolio recommendation and budget-frontier dashboard."""
    return _render(request, "optimizer", "optimizer.html")


@router.get("/dashboards/scenarios", response_class=HTMLResponse)
def scenarios(request: Request) -> HTMLResponse:
    """Interactive what-if dashboard."""
    return _render(request, "scenarios", "scenarios.html")


@router.get("/dashboards/frameworks", response_class=HTMLResponse)
def frameworks(request: Request) -> HTMLResponse:
    """Framework coverage and gap dashboard."""
    return _render(request, "frameworks", "frameworks.html")


@router.get("/dashboards/assets", response_class=HTMLResponse)
def assets(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> HTMLResponse:
    """Asset inventory dashboard rendered directly from canonical records."""
    inputs = load_model_inputs(session)
    context = _context("assets")
    context.update(
        {
            "assets": inputs.assets,
            "total_assets": len(inputs.assets),
            "business_units": sorted({asset.business_unit for asset in inputs.assets}),
        }
    )
    return templates.TemplateResponse(
        request=request,
        name="assets.html",
        context=context,
    )
