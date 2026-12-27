import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.config import get_settings
from app.core.security import decrypt_token, encrypt_token
from app.database.session import get_db
from app.main import create_app
from app.models.user import User


def _make_user(username: str) -> User:
    return User(
        id=uuid.uuid4(),
        github_user_id=1001 if username == "user_a" else 2002,
        github_username=username,
        email=f"{username}@example.com",
        created_at=datetime.now(UTC),
    )


def _build_client_for_user(
    monkeypatch: pytest.MonkeyPatch,
    user: User,
    db_mock: AsyncMock,
) -> TestClient:
    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: user

    async def override_db():
        yield db_mock

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def test_user_cannot_access_other_users_repository(monkeypatch: pytest.MonkeyPatch) -> None:
    """Broken Access Control: User A ditolak (403) saat mengakses repo milik User B."""
    user_a = _make_user("user_a")
    repo_b_id = uuid.uuid4()

    db = AsyncMock()
    # Query join RepositoryAccess -> None (User A tidak punya akses)
    join_result = MagicMock()
    join_result.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=join_result)
    # Repository ada di DB (milik User B) -> harus mengembalikan 403 Forbidden
    db.get = AsyncMock(return_value=MagicMock(id=repo_b_id))

    client = _build_client_for_user(monkeypatch, user_a, db)
    res = client.get(f"/api/v1/repositories/{repo_b_id}")
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "repository_forbidden"


def test_user_cannot_access_other_users_finding(monkeypatch: pytest.MonkeyPatch) -> None:
    """Data Isolation: User A ditolak (403) saat membaca/mengubah finding milik User B."""
    user_a = _make_user("user_a")
    finding_b_id = uuid.uuid4()

    db = AsyncMock()
    join_result = MagicMock()
    join_result.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=join_result)
    db.get = AsyncMock(return_value=MagicMock(id=finding_b_id))

    client = _build_client_for_user(monkeypatch, user_a, db)
    res = client.patch(
        f"/api/v1/findings/{finding_b_id}",
        json={"resolution_status": "resolved"},
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "finding_forbidden"


def test_token_encryption_roundtrip_and_no_secret_in_auth_me(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Secret handling: token terenkripsi Fernet tidak bocor di /auth/me maupun /github/status."""
    from cryptography.fernet import Fernet

    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")
    monkeypatch.setattr(
        settings, "TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8")
    )

    raw_pat = "ghp_super_secret_token_123456789"
    encrypted = encrypt_token(raw_pat)
    assert encrypted != raw_pat
    assert raw_pat not in encrypted
    assert decrypt_token(encrypted) == raw_pat

    user = _make_user("user_a")
    user.encrypted_github_token = encrypted
    client = _build_client_for_user(monkeypatch, user, AsyncMock())

    me_res = client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert raw_pat not in me_res.text
    assert encrypted not in me_res.text
    assert "encrypted_github_token" not in me_res.json()

    gh_res = client.get("/api/v1/github/status")
    assert gh_res.status_code == 200
    assert gh_res.json()["connected"] is True
    assert raw_pat not in gh_res.text
    assert encrypted not in gh_res.text
