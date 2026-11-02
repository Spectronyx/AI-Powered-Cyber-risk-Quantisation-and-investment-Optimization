"""Smoke tests for Phase 0."""

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


def test_settings_loaded() -> None:
    """Verify application configuration defaults."""
    assert settings.seed == 42
    assert settings.n_trials == 10000
    assert settings.version == "0.1.0"


def test_health_endpoint() -> None:
    """Verify /health returns 200 with required status fields."""
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["version"] == "0.1.0"
    assert data["seed"] == 42
    assert data["n_trials"] == 10000
