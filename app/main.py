"""FastAPI application factory, lifespan management, and router registration."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import assets, events, frameworks, health, ingest, nlq, optimize, risk, scenarios
from app.api.events import event_hub
from app.config import settings
from app.db import init_db
from app.scheduler import start_scheduler, stop_scheduler
from app.web.routes import router as web_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialise tables, bind SSE, and start optional continuous re-quantification."""
    init_db()
    event_hub.bind_loop(asyncio.get_running_loop())
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    app = FastAPI(
        title=settings.project_name,
        version=settings.version,
        description=(
            "Continuous Cyber Risk Quantification using Open FAIR Monte Carlo simulation, "
            "EPSS/KEV hazard modeling, MILP-based budget optimization (HiGHS), audited NLQ "
            "and live distribution-bearing dashboards."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(ingest.router)
    app.include_router(risk.router)
    app.include_router(optimize.router)
    app.include_router(assets.router)
    app.include_router(scenarios.router)
    app.include_router(frameworks.router)
    app.include_router(nlq.router)
    app.include_router(events.router)
    app.include_router(web_router)
    app.mount(
        "/static",
        StaticFiles(directory=Path(settings.base_dir) / "app" / "web" / "static"),
        name="static",
    )

    return app


app = create_app()
