import base64
import json
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.ai.providers.base import LLMProvider
from app.ai.review_service import AIReviewService
from app.ai.schemas import FindingSchema, ReviewResultSchema
from app.api.dependencies import get_arq_pool, get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.github.client import GitHubClient
from app.github.webhook import compute_github_signature
from app.main import create_app
from app.models.enums import ReviewStatus, ValidationStatus
from app.models.user import User
from app.workers.review_worker import process_review_job


class _FakeE2EProvider(LLMProvider):
    @property
    def model_name(self) -> str:
        return "gemini-2.5-flash"

    async def analyze_code(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> ReviewResultSchema:
        return ReviewResultSchema(
            findings=[
                FindingSchema(
                    severity="high",
                    category="bug",
                    title="Possible null reference on payment.user",
                    file_path="src/PaymentController.ts",
                    line_number=4,
                    evidence="return payment.user.id;",
                    description="payment.user may be null or undefined.",
                    recommendation="Check payment.user before accessing id.",
                    confidence=0.93,
                )
            ]
        )


async def test_e2e_pr_webhook_to_worker_to_github_to_dashboard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """E2E: PR webhook -> enqueue -> worker analysis + GitHub publish -> dashboard API."""
    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")
    monkeypatch.setattr(settings, "GITHUB_WEBHOOK_SECRET", "e2e-secret")

    repo_id = uuid.uuid4()
    pr_id = uuid.uuid4()
    review_id = uuid.uuid4()
    user_id = uuid.uuid4()

    repo_obj = SimpleNamespace(
        id=repo_id,
        github_repo_id=123456,
        full_name="developer01/payment-api",
        default_branch="main",
        is_active=True,
    )
    pr_obj = SimpleNamespace(
        id=pr_id,
        repository_id=repo_id,
        github_pr_number=24,
        title="Add payment validation",
        author="developer01",
        state="open",
        base_branch="main",
        head_branch="feat/pay",
        head_sha="sha-e2e-001",
    )
    review_obj = SimpleNamespace(
        id=review_id,
        pull_request_id=pr_id,
        head_sha="sha-e2e-001",
        trigger_action="opened",
        status=ReviewStatus.RECEIVED.value,
        model_name=None,
        started_at=None,
        completed_at=None,
        created_at=datetime.now(UTC),
        error_message=None,
    )
    stored_findings: list[SimpleNamespace] = []

    # 1. Webhook diterima FastAPI & memasukkan job ke ARQ queue
    enqueued_jobs: list[dict] = []

    async def fake_enqueue(_pool, **kwargs):
        enqueued_jobs.append({**kwargs, "review_id": str(review_id)})
        return f"review:{review_id}"

    monkeypatch.setattr("app.services.webhook_service.enqueue_review_job", fake_enqueue)
    monkeypatch.setattr(
        "app.services.webhook_service._find_connected_repository",
        AsyncMock(return_value=repo_obj),
    )

    webhook_db = AsyncMock()
    webhook_db.add = MagicMock()
    webhook_db.flush = AsyncMock()
    webhook_db.commit = AsyncMock()

    def _assign_id(obj: object) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = review_id  # type: ignore[attr-defined]

    webhook_db.refresh = AsyncMock(side_effect=_assign_id)
    pr_query_res = MagicMock()
    pr_query_res.scalar_one_or_none.return_value = pr_obj
    webhook_db.execute = AsyncMock(return_value=pr_query_res)

    app = create_app()

    async def override_db():
        yield webhook_db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_arq_pool] = lambda: AsyncMock()

    client = TestClient(app)
    webhook_payload = {
        "action": "opened",
        "number": 24,
        "repository": {"id": 123456, "full_name": "developer01/payment-api"},
        "pull_request": {
            "title": "Add payment validation",
            "user": {"login": "developer01"},
            "state": "open",
            "head": {"ref": "feat/pay", "sha": "sha-e2e-001"},
            "base": {"ref": "main"},
        },
    }
    raw_body = json.dumps(webhook_payload).encode("utf-8")
    sig = compute_github_signature(raw_body, "e2e-secret")

    wh_res = client.post(
        "/api/v1/webhooks/github",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-GitHub-Event": "pull_request",
            "X-GitHub-Delivery": "e2e-del-001",
            "X-Hub-Signature-256": sig,
        },
    )
    assert wh_res.status_code == 202
    assert wh_res.json()["status"] == "queued"
    assert len(enqueued_jobs) == 1

    # 2. Worker menjalankan analisis penuh + mempublikasikan inline comment ke GitHub
    sample_ts = (
        "export async function pay(payment: any) {\n"
        "  if (!payment) return null;\n"
        "  const total = payment.amount;\n"
        "  return payment.user.id;\n"
        "}\n"
    )
    sample_diff = (
        "diff --git a/src/PaymentController.ts b/src/PaymentController.ts\n"
        "index 1111111..2222222 100644\n"
        "--- a/src/PaymentController.ts\n"
        "+++ b/src/PaymentController.ts\n"
        "@@ -2,3 +2,4 @@ export async function pay(payment: any) {\n"
        "   if (!payment) return null;\n"
        "   const total = payment.amount;\n"
        "+  return payment.user.id;\n"
        " }\n"
    )
    published_github_payloads: list[dict] = []

    def gh_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        accept = request.headers.get("Accept")
        if path.endswith("/pulls/24") and accept == "application/vnd.github.diff":
            return httpx.Response(200, text=sample_diff)
        if path.endswith("/pulls/24"):
            return httpx.Response(200, json={"number": 24, "head": {"sha": "sha-e2e-001"}})
        if path.endswith("/contents/src/PaymentController.ts"):
            b64 = base64.b64encode(sample_ts.encode("utf-8")).decode("ascii")
            return httpx.Response(
                200,
                json={"encoding": "base64", "size": len(sample_ts), "content": b64},
            )
        if path.endswith("/pulls/24/reviews") and request.method == "POST":
            published_github_payloads.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(201, json={"id": 777001})
        return httpx.Response(404, json={"message": "Not Found"})

    gh_client = GitHubClient(token="e2e-token", transport=httpx.MockTransport(gh_handler))
    monkeypatch.setattr("app.workers.review_worker.GitHubClient", lambda **_kw: gh_client)
    monkeypatch.setattr(
        "app.workers.review_worker._resolve_repo_github_token",
        AsyncMock(return_value="e2e-token"),
    )
    monkeypatch.setattr(
        "app.workers.review_worker.AIReviewService",
        lambda: AIReviewService(provider=_FakeE2EProvider()),
    )
    monkeypatch.setattr("app.analyzer.static_analysis._resolve_binary", lambda *_a: None)

    worker_db = AsyncMock()
    worker_db.add = MagicMock()
    worker_db.get = AsyncMock(return_value=review_obj)
    worker_db.scalar = AsyncMock(side_effect=[pr_obj, repo_obj])
    worker_db.commit = AsyncMock()
    worker_db.refresh = AsyncMock()
    worker_db.rollback = AsyncMock()

    async def fake_persist(_db, _rev_id, validated_items):
        stored_findings.clear()
        for item in validated_items:
            stored_findings.append(
                SimpleNamespace(
                    id=uuid.uuid4(),
                    review_id=review_id,
                    file_path=item.file_path,
                    line_number=item.line_number,
                    diff_side=item.diff_side,
                    diff_line=item.diff_line,
                    diff_position=item.diff_position,
                    severity=item.severity,
                    category=item.category,
                    title=item.title,
                    description=item.description,
                    evidence=item.evidence,
                    recommendation=item.recommendation,
                    confidence=item.confidence,
                    validation_status=item.validation_status,
                    resolution_status="open",
                    source=item.source,
                    created_at=datetime.now(UTC),
                    review_comments=[],
                )
            )
        return stored_findings

    monkeypatch.setattr("app.workers.review_worker._persist_findings", fake_persist)
    monkeypatch.setattr(
        "app.github.review_publisher._get_already_published_finding_ids",
        AsyncMock(return_value=set()),
    )

    session_cm = MagicMock()
    session_cm.__aenter__ = AsyncMock(return_value=worker_db)
    session_cm.__aexit__ = AsyncMock(return_value=None)
    monkeypatch.setattr("app.workers.review_worker.AsyncSessionLocal", lambda: session_cm)

    job_result = await process_review_job(
        {},
        repository_id=str(repo_id),
        pull_request_id=str(pr_id),
        review_id=str(review_id),
        head_sha="sha-e2e-001",
        delivery_id="e2e-del-001",
    )

    assert job_result["status"] == ReviewStatus.COMPLETED.value
    assert review_obj.status == ReviewStatus.COMPLETED.value
    assert len(published_github_payloads) == 1
    assert published_github_payloads[0]["commit_id"] == "sha-e2e-001"
    assert published_github_payloads[0]["comments"][0]["path"] == "src/PaymentController.ts"

    # 3. Dashboard API membaca hasil review dan findings
    authed_user = User(id=user_id, github_user_id=123, github_username="developer01")
    app.dependency_overrides[get_current_user] = lambda: authed_user
    monkeypatch.setattr(
        "app.api.routes.reviews.ensure_user_has_review_access",
        AsyncMock(return_value=review_obj),
    )
    monkeypatch.setattr(
        "app.api.routes.reviews.list_review_findings",
        AsyncMock(return_value=(stored_findings, len(stored_findings))),
    )

    rev_res = client.get(f"/api/v1/reviews/{review_id}")
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "completed"

    findings_res = client.get(f"/api/v1/reviews/{review_id}/findings")
    assert findings_res.status_code == 200
    data = findings_res.json()
    assert data["total"] == 1
    assert data["data"][0]["validation_status"] == ValidationStatus.VALID.value
    assert data["data"][0]["evidence"] == "return payment.user.id;"
