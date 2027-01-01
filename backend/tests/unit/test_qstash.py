import base64
import hashlib
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import httpx
import jwt
import pytest
from fastapi import HTTPException

from app.core.config import Settings
from app.workers import qstash_jobs as jobs


@pytest.fixture
def queue(monkeypatch):
    config = Settings(
        _env_file=None,
        QUEUE_BACKEND="qstash",
        QSTASH_TOKEN="fake",
        QSTASH_CURRENT_SIGNING_KEY="a" * 40,
        QSTASH_NEXT_SIGNING_KEY="b" * 40,
        QSTASH_CALLBACK_URL="https://example.org/api/v1/jobs/review",
    )
    monkeypatch.setattr(jobs, "get_settings", lambda: config)
    return config


def signed(queue, body):
    claims = dict(
        iss="Upstash",
        sub=queue.QSTASH_CALLBACK_URL,
        exp=int(time.time()) + 60,
        nbf=int(time.time()) - 10,
        body=base64.urlsafe_b64encode(hashlib.sha256(body).digest()).decode(),
    )
    signature = jwt.encode(claims, queue.QSTASH_NEXT_SIGNING_KEY, algorithm="HS256")
    return SimpleNamespace(
        body=AsyncMock(return_value=body), headers={"Upstash-Signature": signature}
    )


async def test_tampered(queue):
    request = signed(queue, b"{}")
    request.body.return_value = b'{"wrong":true}'
    with pytest.raises(HTTPException) as error:
        await jobs.receive(request)
    assert error.value.status_code == 401


async def test_queue_delivery_once(queue, monkeypatch):
    review = SimpleNamespace(id=uuid4(), pull_request_id=uuid4(), status="queued", head_sha="abc")
    request = signed(queue, jobs.Job(review_id=review.id).model_dump_json().encode())
    session = AsyncMock()
    db = session.__aenter__.return_value
    db.scalar.return_value = review
    db.get.return_value = SimpleNamespace(id=review.pull_request_id, repository_id=uuid4())
    monkeypatch.setattr(jobs, "AsyncSessionLocal", Mock(return_value=session))
    run = AsyncMock(return_value={"status": "completed"})
    monkeypatch.setattr(jobs, "process_review_job", run)
    assert (await jobs.receive(request))["status"] == "completed"
    assert (await jobs.receive(request))["status"] == "duplicate"
    run.assert_awaited_once()


async def test_publish_minimal(queue, monkeypatch):
    post = AsyncMock(
        return_value=httpx.Response(
            200, json={"messageId": "msg"}, request=httpx.Request("POST", "https://example.org")
        )
    )
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    key = str(uuid4())
    assert await jobs.publish(key) == "msg"
    assert post.call_args.kwargs["json"] == {"review_id": key}
    assert post.call_args.kwargs["headers"]["Upstash-Deduplication-Id"] == key
