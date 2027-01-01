import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest

from app.core.exceptions import AppError
from app.github.client import GitHubClient
from app.github.pass_review import complete_context, publish_pass_if_resolved
from app.models.review import Review

SHA = "a" * 40


def test_require_full_diff():
    file = SimpleNamespace(truncated=False, content="example")
    context = SimpleNamespace(changed_files=[file], skipped_files=[])
    assert complete_context(context, 1)
    assert not complete_context(context, 2)
    file.truncated = True
    assert not complete_context(context, 1)
    file.truncated = False
    file.content = None
    assert not complete_context(context, 1)
    context.changed_files = []
    assert not complete_context(context, 0)


@pytest.mark.parametrize(("head", "count"), [(SHA, 2), (SHA, 0), ("new", 2)])
async def test_pass_transition(head, count):
    db = AsyncMock()
    db.scalar.side_effect = [head, count]
    review = Review(pull_request_id=uuid4(), head_sha=SHA, created_at=datetime.now(UTC))
    client = AsyncMock()
    client.publish_pass_once.return_value = True
    result = await publish_pass_if_resolved(db, client, review, "owner", "repo", 9)
    if head != SHA or not count:
        assert not result
        client.publish_pass_once.assert_not_called()
        return
    assert result
    assert review.resolved_count == count
    body = client.publish_pass_once.call_args.args[-1]
    for part in (
        "AI Review Passed",
        "Previous findings: 2",
        "Current findings: 0",
        "Resolved issues: 2",
        SHA[:7],
    ):
        assert part in body


async def test_retry_checks_all_pages_and_never_approves():
    posted = []

    def handle(request):
        if request.method == "POST":
            payload = json.loads(request.content)
            assert payload["event"] == "COMMENT"
            posted.append(payload)
            return httpx.Response(201, json={"id": 1})
        if request.url.path.endswith("/reviews"):
            if request.url.params["page"] == "1":
                return httpx.Response(200, json=[], headers={"Link": '<next>; rel="next"'})
            return httpx.Response(200, json=posted)
        return httpx.Response(200, json={"head": {"sha": SHA}, "state": "open"})

    client = GitHubClient("test", transport=httpx.MockTransport(handle))
    assert await client.publish_pass_once("a", "b", 9, SHA, "ok")
    assert not await client.publish_pass_once("a", "b", 9, SHA, "ok")
    assert len(posted) == 1


@pytest.mark.parametrize("head", [SHA, "new"])
async def test_stale_or_uncertain_delivery(head):
    calls = []

    def handle(request):
        if request.method == "POST":
            calls.append(request)
            raise httpx.ReadTimeout("timeout")
        if request.url.path.endswith("/reviews"):
            return httpx.Response(200, json=[])
        return httpx.Response(200, json={"head": {"sha": head}, "state": "open"})

    client = GitHubClient("test", transport=httpx.MockTransport(handle))
    if head == SHA:
        with pytest.raises(AppError):
            await client.publish_pass_once("a", "b", 9, SHA, "ok")
        assert len(calls) == 1
    else:
        assert not await client.publish_pass_once("a", "b", 9, SHA, "ok")
        assert not calls


async def test_dashboard_pass_requires_completed_publication():
    from app.github.pass_history import get_pass_summary

    db = AsyncMock()
    review = Review(status="completed", resolved_count=2)
    summary = await get_pass_summary(db, review)
    assert summary.model_dump() == {
        "previous_findings": 2,
        "current_findings": 0,
        "resolved_issues": 2,
    }
    review.status = "failed"
    assert await get_pass_summary(db, review) is None
    review.status = "completed"
    review.resolved_count = 0
    assert await get_pass_summary(db, review) is None
    db.execute.assert_not_called()


async def test_dashboard_legacy_pass_matches_bot_commit_and_run():
    from app.github.pass_history import matching_count

    now = datetime.now(UTC)
    review = Review(head_sha=SHA, started_at=now, completed_at=now)
    item = {
        "user": {"login": "demo[bot]", "type": "Bot"},
        "commit_id": SHA,
        "submitted_at": now.isoformat(),
        "body": "- Previous findings: 1\n- Current findings: 0\n- Resolved issues: 1\n"
        f"<!-- pr-reviewer:passed:{SHA} -->",
    }
    assert matching_count(item, review, "demo") == 1
    assert matching_count(item, review, "another") is None
    assert matching_count(dict(item, commit_id="old"), review, "demo") is None
    assert matching_count(dict(item, submitted_at="2020-01-01T00:00:00Z"), review, "demo") is None
    assert matching_count(dict(item, body="No findings"), review, "demo") is None
