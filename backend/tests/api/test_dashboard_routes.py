import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_arq_pool, get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.main import create_app
from app.models.user import User


def _build_authed_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")
    app = create_app()
    user = User(
        id=uuid.uuid4(),
        github_user_id=12345,
        github_username="developer01",
    )
    app.dependency_overrides[get_current_user] = lambda: user

    async def override_db():
        yield AsyncMock()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_arq_pool] = lambda: AsyncMock()
    return TestClient(app)


def test_list_and_connect_repositories(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _build_authed_client(monkeypatch)
    repo_obj = SimpleNamespace(
        id=uuid.uuid4(),
        github_repo_id=999,
        full_name="developer01/payment-api",
        default_branch="main",
        private=False,
        is_active=True,
        webhook_configured=False,
        created_at=datetime.now(UTC),
    )

    monkeypatch.setattr(
        "app.api.routes.repositories.list_user_repositories",
        AsyncMock(return_value=([repo_obj], 1)),
    )
    list_res = client.get("/api/v1/repositories")
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1
    assert list_res.json()["data"][0]["full_name"] == "developer01/payment-api"

    monkeypatch.setattr(
        "app.api.routes.repositories.connect_repository",
        AsyncMock(return_value=repo_obj),
    )
    create_res = client.post(
        "/api/v1/repositories",
        json={"full_name": "developer01/payment-api"},
    )
    assert create_res.status_code == 201
    assert create_res.json()["github_repo_id"] == 999


def test_trigger_manual_review_and_get_status(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _build_authed_client(monkeypatch)
    pr_id = uuid.uuid4()
    review_id = uuid.uuid4()
    review_obj = SimpleNamespace(
        id=review_id,
        pull_request_id=pr_id,
        head_sha="abc123sha",
        trigger_action="manual",
        status="queued",
        model_name=None,
        started_at=None,
        completed_at=None,
        created_at=datetime.now(UTC),
        error_message=None,
    )

    monkeypatch.setattr(
        "app.api.routes.reviews.create_manual_review",
        AsyncMock(return_value=review_obj),
    )
    post_res = client.post("/api/v1/reviews", json={"pull_request_id": str(pr_id)})
    assert post_res.status_code == 202
    assert post_res.json()["status"] == "queued"

    monkeypatch.setattr(
        "app.api.routes.reviews.ensure_user_has_review_access",
        AsyncMock(return_value=review_obj),
    )
    status_res = client.get(f"/api/v1/reviews/{review_id}/status")
    assert status_res.status_code == 200
    assert status_res.json()["head_sha"] == "abc123sha"


def test_patch_finding_rejects_invalid_resolution_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _build_authed_client(monkeypatch)
    finding_id = uuid.uuid4()

    res = client.patch(
        f"/api/v1/findings/{finding_id}",
        json={"resolution_status": "hacked_status"},
    )
    assert res.status_code == 422
