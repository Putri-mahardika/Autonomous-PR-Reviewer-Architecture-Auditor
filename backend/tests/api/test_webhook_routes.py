import json
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_arq_pool
from app.core.config import get_settings
from app.database.session import get_db
from app.github.webhook import compute_github_signature
from app.main import create_app
from app.schemas.github import WebhookAckResponse

TEST_SECRET = "test-webhook-secret-key"


def _build_test_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")
    monkeypatch.setattr(settings, "GITHUB_WEBHOOK_SECRET", TEST_SECRET)
    app = create_app()

    async def override_get_db() -> Any:
        yield AsyncMock()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_arq_pool] = lambda: None
    return TestClient(app)


def test_webhook_rejects_missing_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _build_test_client(monkeypatch)
    body = json.dumps({"action": "opened"}).encode("utf-8")

    response = client.post(
        "/api/v1/webhooks/github",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-GitHub-Event": "pull_request",
            "X-GitHub-Delivery": "del-001",
        },
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_webhook_signature"


def test_webhook_rejects_invalid_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _build_test_client(monkeypatch)
    body = json.dumps({"action": "opened"}).encode("utf-8")

    response = client.post(
        "/api/v1/webhooks/github",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-GitHub-Event": "pull_request",
            "X-GitHub-Delivery": "del-002",
            "X-Hub-Signature-256": "sha256=deadbeef",
        },
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_webhook_signature"


def test_webhook_requires_event_and_delivery_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _build_test_client(monkeypatch)
    body = json.dumps({"action": "opened"}).encode("utf-8")
    sig = compute_github_signature(body, TEST_SECRET)

    response = client.post(
        "/api/v1/webhooks/github",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": sig,
        },
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "missing_webhook_headers"


def test_webhook_accepts_valid_opened_event(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _build_test_client(monkeypatch)
    payload = {
        "action": "opened",
        "number": 24,
        "repository": {"id": 123456, "full_name": "developer01/payment-api"},
        "pull_request": {
            "title": "Add payment validation",
            "user": {"login": "developer01"},
            "state": "open",
            "head": {"ref": "feat/payment", "sha": "abc123def456"},
            "base": {"ref": "main", "sha": "000111222333"},
        },
    }
    body = json.dumps(payload).encode("utf-8")
    sig = compute_github_signature(body, TEST_SECRET)

    mock_handle = AsyncMock(
        return_value=WebhookAckResponse(
            status="queued",
            delivery_id="del-003",
            message="Webhook accepted and review job queued",
        )
    )
    monkeypatch.setattr("app.api.routes.webhook.handle_github_webhook", mock_handle)

    response = client.post(
        "/api/v1/webhooks/github",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-GitHub-Event": "pull_request",
            "X-GitHub-Delivery": "del-003",
            "X-Hub-Signature-256": sig,
        },
    )
    assert response.status_code == 202
    data = response.json()
    assert data["status"] == "queued"
    assert data["delivery_id"] == "del-003"
    mock_handle.assert_awaited_once()


def test_webhook_ignores_unsupported_action(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _build_test_client(monkeypatch)
    payload = {"action": "labeled", "number": 24}
    body = json.dumps(payload).encode("utf-8")
    sig = compute_github_signature(body, TEST_SECRET)

    response = client.post(
        "/api/v1/webhooks/github",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-GitHub-Event": "pull_request",
            "X-GitHub-Delivery": "del-004",
            "X-Hub-Signature-256": sig,
        },
    )
    assert response.status_code == 202
    assert response.json()["status"] == "ignored"
