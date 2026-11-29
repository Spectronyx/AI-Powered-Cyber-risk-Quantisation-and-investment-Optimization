"""Engine, session and schema-initialisation helpers for SQLite persistence."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.config import settings

# Imported for their table registration side effect; re-exported for convenience.
from app.models import (  # noqa: F401
    ActionRecord,
    AssetRecord,
    FindingRecord,
    PostureMetricRecord,
    RiskSnapshotRecord,
    ScenarioRecord,
    TelemetryObservationRecord,
)


def make_engine(db_url: str | None = None) -> Engine:
    """Build an engine; in-memory SQLite uses StaticPool so all sessions share one DB."""
    url = settings.db_url if db_url is None else db_url
    if url == "sqlite://":
        return create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    if url.startswith("sqlite:"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return the process-wide cached engine."""
    return make_engine()


def init_db(engine: Engine | None = None) -> None:
    """Create all declared tables on the supplied (or default) engine."""
    SQLModel.metadata.create_all(engine if engine is not None else get_engine())


def get_session() -> Iterator[Session]:
    """FastAPI dependency yielding a scoped session."""
    with Session(get_engine()) as session:
        yield session
