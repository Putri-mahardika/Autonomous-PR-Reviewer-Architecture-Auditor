from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from sqlalchemy.dialects.postgresql import dialect

from app.core.exceptions import ForbiddenError
from app.github.client import GitHubClient
from app.services import repository_service as service


async def test_open_pull_pages():
    def handler(req):
        assert req.url.params["state"] == "open"
        page = int(req.url.params["page"])
        headers = {"Link": '<https://api.github.com/repos/me/a/pulls?page=2>; rel="next"'}
        return httpx.Response(200, json=[{"number": page}], headers=headers if page == 1 else {})

    client = GitHubClient(token="test", transport=httpx.MockTransport(handler))
    assert await client.list_open_pulls("me", "a") == [{"number": 1}, {"number": 2}]


def test_public_read_access_does_not_grant_management():
    user = SimpleNamespace(github_user_id=10)
    service.require_manager(user, {"owner": {"id": 10}})
    service.require_manager(user, {"permissions": {"admin": True}})
    with pytest.raises(ForbiddenError):
        service.require_manager(user, {"owner": {"id": 11}, "permissions": {"pull": True}})


@pytest.mark.parametrize("installation", [None, 25])
async def test_sync_existing_connection(monkeypatch, installation):
    db, client = AsyncMock(), AsyncMock()
    db.scalar.return_value = datetime.now(UTC)
    repo = SimpleNamespace(
        id=uuid4(),
        full_name="me/a",
        github_repo_id=8,
        github_installation_id=7,
        webhook_configured=True,
    )
    user = SimpleNamespace(github_expires_at=None, id=uuid4(), github_user_id=10)
    monkeypatch.setattr(service, "ensure_user_has_repo_access", AsyncMock(return_value=repo))
    monkeypatch.setattr(service, "_resolve_github_token_for_user", lambda _: "test")
    monkeypatch.setattr(service, "GitHubClient", lambda token: client)
    monkeypatch.setattr(service, "get_installation_access_token", AsyncMock(return_value="app"))
    monkeypatch.setattr(service, "installation_for", AsyncMock(return_value=installation))
    client.get_repository.return_value = {"id": 8, "owner": {"id": 10}}
    item = {
        "number": 5,
        "title": "Fix",
        "head": {"ref": "fix", "sha": "abc"},
        "base": {"ref": "main"},
        "user": None,
    }
    client.list_open_pulls.return_value = [item, item]
    await service.sync_repository(db, user, repo.id)
    assert repo.github_installation_id == installation
    assert not repo.webhook_configured
    if installation:
        client.list_open_pulls.assert_awaited_once_with("me", "a")
        sql = db.execute.await_args.args[0].compile(dialect=dialect())
        assert "ON CONFLICT" in str(sql)
        assert sql.params["head_sha_m0"] == "abc"
        assert "head_sha_m1" not in sql.params
    else:
        client.list_open_pulls.assert_not_awaited()
    client.get_repository.return_value["id"] = 99
    with pytest.raises(ForbiddenError):
        await service.sync_repository(db, user, repo.id)
