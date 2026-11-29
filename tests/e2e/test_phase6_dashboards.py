"""End-to-end checks for server-rendered dashboards."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session

from app.db import get_session, make_engine
from app.main import app
from scripts.seed_db import seed_database

BANNER = "Inputs are modelled assumptions. The decision logic is what is being demonstrated."


@pytest.fixture()
def web_client(tmp_path: Path) -> Iterator[TestClient]:
    engine: Engine = make_engine(f"sqlite:///{tmp_path / 'web.db'}")
    seed_database(Path("data"), engine)

    def override_session() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    "path",
    [
        "/dashboards/executive",
        "/dashboards/optimizer",
        "/dashboards/scenarios",
        "/dashboards/frameworks",
        "/dashboards/assets",
    ],
)
def test_dashboard_renders_with_permanent_banner(
    web_client: TestClient, path: str
) -> None:
    response = web_client.get(path)
    assert response.status_code == 200
    assert BANNER in response.text
    assert "plotly" in response.text.lower()


def test_root_redirects_to_executive_dashboard(web_client: TestClient) -> None:
    response = web_client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/dashboards/executive"


def test_static_assets_are_served(web_client: TestClient) -> None:
    script = web_client.get("/static/app.js")
    assert script.status_code == 200
    assert "formatINR" in script.text
    styles = web_client.get("/static/style.css")
    assert styles.status_code == 200
    assert "assumption-banner" in styles.text
