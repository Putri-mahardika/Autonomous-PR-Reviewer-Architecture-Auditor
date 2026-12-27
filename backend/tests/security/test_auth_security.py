import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/auth/me"),
        ("GET", "/api/v1/github/status"),
        ("GET", "/api/v1/repositories"),
        ("GET", "/api/v1/reviews"),
        ("GET", "/api/v1/findings"),
    ],
)
def test_private_endpoints_require_authentication(
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    path: str,
) -> None:
    """Memastikan seluruh endpoint privat menolak request tanpa session/JWT (HTTP 401)."""
    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")
    client = TestClient(create_app())

    response = client.request(method, path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "missing_token"
