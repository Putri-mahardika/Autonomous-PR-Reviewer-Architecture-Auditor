import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import IntegrityError

from app.services.webhook_service import handle_github_webhook


async def test_duplicate_delivery_id_does_not_enqueue_second_job() -> None:
    """Memastikan pengiriman ulang webhook dengan delivery_id sama tidak membuat job ganda."""
    db = AsyncMock()
    db.add = MagicMock()
    # Simulasi UNIQUE constraint error dari PostgreSQL pada delivery_id duplikat
    db.flush = AsyncMock(
        side_effect=IntegrityError("INSERT", {}, Exception("duplicate key value"))
    )
    arq_pool = AsyncMock()

    payload = {
        "action": "synchronize",
        "number": 24,
        "repository": {"id": 123, "full_name": "developer01/payment-api"},
        "pull_request": {
            "head": {"ref": "feat/pay", "sha": "def456"},
            "base": {"ref": "main"},
        },
    }

    result = await handle_github_webhook(
        db,
        delivery_id="dup-delivery-001",
        event_type="pull_request",
        payload=payload,
        arq_pool=arq_pool,
    )

    assert result.status == "duplicate"
    assert result.delivery_id == "dup-delivery-001"
    db.rollback.assert_awaited_once()
    arq_pool.enqueue_job.assert_not_awaited()


async def test_valid_webhook_enqueues_job_with_exact_head_sha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Memastikan webhook valid membuat Review terikat head_sha lalu memasukkannya ke ARQ."""
    repo_id = uuid.uuid4()
    repo_mock = MagicMock(
        id=repo_id,
        github_repo_id=123,
        full_name="developer01/payment-api",
        default_branch="main",
        is_active=True,
    )

    db = AsyncMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    def fake_refresh(obj: object) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()  # type: ignore[attr-defined]

    db.refresh = AsyncMock(side_effect=fake_refresh)

    # Query pertama: PR belum ada -> None
    pr_result = MagicMock()
    pr_result.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=pr_result)

    monkeypatch.setattr(
        "app.services.webhook_service._find_connected_repository",
        AsyncMock(return_value=repo_mock),
    )

    enqueue_mock = AsyncMock(return_value="review:123")
    monkeypatch.setattr("app.services.webhook_service.enqueue_review_job", enqueue_mock)

    arq_pool = AsyncMock()
    payload = {
        "action": "opened",
        "number": 24,
        "repository": {"id": 123, "full_name": "developer01/payment-api"},
        "pull_request": {
            "title": "Add payment validation",
            "user": {"login": "developer01"},
            "state": "open",
            "head": {"ref": "feat/pay", "sha": "abc123sha"},
            "base": {"ref": "main"},
        },
    }

    result = await handle_github_webhook(
        db,
        delivery_id="del-unique-100",
        event_type="pull_request",
        payload=payload,
        arq_pool=arq_pool,
    )

    assert result.status == "queued"
    enqueue_mock.assert_awaited_once()
    call_kwargs = enqueue_mock.await_args.kwargs
    assert call_kwargs["head_sha"] == "abc123sha"
    assert call_kwargs["delivery_id"] == "del-unique-100"
    assert call_kwargs["repository_id"] == str(repo_id)
