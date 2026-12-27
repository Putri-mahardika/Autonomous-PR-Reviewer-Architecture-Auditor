from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app


def test_api_v1_health_returns_200_when_db_and_redis_ok(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mengembalikan HTTP 200 dengan status ok saat PostgreSQL dan Redis sehat."""
    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")
    monkeypatch.setattr("app.api.routes.health._check_database", AsyncMock(return_value="ok"))
    monkeypatch.setattr("app.api.routes.health._check_redis", AsyncMock(return_value="ok"))

    client = TestClient(create_app())
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "environment": "test",
        "database": "ok",
        "redis": "ok",
    }


def test_api_v1_health_returns_503_when_dependency_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mengembalikan HTTP 503 degraded saat database atau Redis tidak bisa dijangkau."""
    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")
    monkeypatch.setattr(
        "app.api.routes.health._check_database",
        AsyncMock(return_value="unavailable"),
    )
    monkeypatch.setattr("app.api.routes.health._check_redis", AsyncMock(return_value="ok"))

    client = TestClient(create_app())
    response = client.get("/api/v1/health")

    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "degraded"
    assert data["database"] == "unavailable"
    assert data["redis"] == "ok"
