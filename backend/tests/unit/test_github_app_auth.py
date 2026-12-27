from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.config import get_settings
from app.github.app_auth import (
    clear_installation_token_cache,
    create_app_jwt,
    get_installation_access_token,
    get_repo_installation_id,
)
from app.workers.review_worker import _resolve_repo_github_token


def _generate_test_rsa_pem() -> tuple[str, str]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return priv_pem, pub_pem


def test_create_app_jwt_signs_valid_rs256_token() -> None:
    priv_pem, pub_pem = _generate_test_rsa_pem()
    token = create_app_jwt(app_id="123456", private_key=priv_pem.replace("\n", "\\n"))
    decoded = jwt.decode(token, pub_pem, algorithms=["RS256"])
    assert decoded["iss"] == "123456"
    assert decoded["exp"] > decoded["iat"]


async def test_get_installation_access_token_exchanges_and_caches() -> None:
    clear_installation_token_cache()
    priv_pem, _ = _generate_test_rsa_pem()
    calls = 0
    expires = (datetime.now(UTC) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.url.path == "/app/installations/98765/access_tokens"
        assert request.headers["Authorization"].startswith("Bearer ")
        return httpx.Response(201, json={"token": "ghs_install_tok_abc", "expires_at": expires})

    transport = httpx.MockTransport(handler)
    tok1 = await get_installation_access_token(
        98765, app_id="123456", private_key=priv_pem, transport=transport
    )
    tok2 = await get_installation_access_token(
        98765, app_id="123456", private_key=priv_pem, transport=transport
    )
    assert tok1 == "ghs_install_tok_abc"
    assert tok2 == "ghs_install_tok_abc"
    # Pemanggilan kedua harus memakai cache tanpa hit GitHub API lagi
    assert calls == 1


async def test_get_repo_installation_id_returns_id_or_none() -> None:
    priv_pem, _ = _generate_test_rsa_pem()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/repos/org/app/installation":
            return httpx.Response(200, json={"id": 555444})
        return httpx.Response(404, json={"message": "Not Found"})

    transport = httpx.MockTransport(handler)
    assert (
        await get_repo_installation_id(
            "org", "app", app_id="123456", private_key=priv_pem, transport=transport
        )
        == 555444
    )
    assert (
        await get_repo_installation_id(
            "org", "missing", app_id="123456", private_key=priv_pem, transport=transport
        )
        is None
    )


async def test_worker_prefers_github_app_installation_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "GITHUB_APP_ID", "123456")
    monkeypatch.setattr(settings, "GITHUB_APP_PRIVATE_KEY", "dummy-pem")
    monkeypatch.setattr(
        "app.workers.review_worker.get_installation_access_token",
        AsyncMock(return_value="ghs_installation_token"),
    )

    repo = SimpleNamespace(id="repo-1", github_installation_id=98765)
    token = await _resolve_repo_github_token(AsyncMock(), repo)  # type: ignore[arg-type]
    assert token == "ghs_installation_token"
