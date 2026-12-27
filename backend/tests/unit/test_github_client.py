import httpx
import pytest

from app.core.exceptions import (
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    UnauthorizedError,
)
from app.github.client import GitHubClient


async def test_get_pull_request_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-token"
        assert request.headers["X-GitHub-Api-Version"] == "2022-11-28"
        return httpx.Response(200, json={"number": 24, "title": "Add payment validation"})

    client = GitHubClient(token="test-token", transport=httpx.MockTransport(handler))
    pr = await client.get_pull_request("developer01", "payment-api", 24)
    assert pr["number"] == 24
    assert pr["title"] == "Add payment validation"


async def test_get_pull_request_diff_uses_diff_accept_header() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Accept"] == "application/vnd.github.diff"
        return httpx.Response(200, text="diff --git a/a.ts b/a.ts\n+const x = 1;")

    client = GitHubClient(token="test-token", transport=httpx.MockTransport(handler))
    diff = await client.get_pull_request_diff("developer01", "payment-api", 24)
    assert "+const x = 1;" in diff


@pytest.mark.parametrize(
    ("status_code", "headers", "expected_exc"),
    [
        (401, {}, UnauthorizedError),
        (403, {}, ForbiddenError),
        (403, {"X-RateLimit-Remaining": "0"}, RateLimitError),
        (404, {}, NotFoundError),
        (429, {}, RateLimitError),
    ],
)
async def test_github_client_maps_error_statuses_without_retry(
    status_code: int,
    headers: dict[str, str],
    expected_exc: type[Exception],
) -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status_code, headers=headers, json={"message": "error"})

    client = GitHubClient(
        token="test-token",
        max_retries=3,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(expected_exc):
        await client.get_repository("developer01", "payment-api")

    # Error 4xx tidak boleh di-retry
    assert calls == 1


async def test_github_client_retries_on_server_error(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fast_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr("app.github.client.asyncio.sleep", fast_sleep)

    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(502, json={"message": "bad gateway"})
        return httpx.Response(200, json={"id": 123, "full_name": "developer01/payment-api"})

    client = GitHubClient(
        token="test-token",
        max_retries=3,
        transport=httpx.MockTransport(handler),
    )
    repo = await client.get_repository("developer01", "payment-api")
    assert repo["id"] == 123
    assert attempts == 3
