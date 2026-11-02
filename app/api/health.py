"""Health and status endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import settings

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    status: str
    version: str
    seed: int
    n_trials: int


@router.get("/health", response_model=HealthResponse, summary="System health check")
def get_health() -> HealthResponse:
    """Return system operational status and simulation parameters."""
    return HealthResponse(
        status="healthy",
        version=settings.version,
        seed=settings.seed,
        n_trials=settings.n_trials,
    )
