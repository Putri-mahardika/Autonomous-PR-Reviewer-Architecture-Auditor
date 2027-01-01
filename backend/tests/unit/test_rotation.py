from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest

from app.core.exceptions import AppError
from app.models.user import User
from app.services import auth_service as auth


async def test_rotate(monkeypatch):
    db = AsyncMock()
    user = User(id=uuid4(), encrypted_github_token="old")
    db.scalar.return_value = user
    with pytest.raises(AppError, match="Reconnect"):
        await auth.rotate(db, user)
    monkeypatch.setattr(auth, "encrypt_token", lambda v: "encrypted-" + v)
    monkeypatch.setattr(auth, "decrypt_token", lambda v: v.removeprefix("encrypted-"))
    auth.save_refresh(user, {"refresh_token": "first"})
    post = AsyncMock(
        return_value=httpx.Response(
            200,
            request=httpx.Request("POST", auth.GITHUB_TOKEN_URL),
            json=dict(
                access_token="next",
                refresh_token="second",
                expires_in=28800,
                refresh_token_expires_in=15897600,
            ),
        )
    )
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    await auth.rotate(db, user)
    assert post.call_args.kwargs["data"]["refresh_token"] == "first"
    assert user.encrypted_github_token == "encrypted-next"
    assert user.encrypted_refresh_token == "encrypted-second"
    assert user.refresh_expires_at > user.github_expires_at
    db.commit.assert_awaited_once()
    # Simulate a second request observing the winner after taking the lock.
    await auth.rotate(db, User(id=user.id, encrypted_github_token="old"))
    post.assert_awaited_once()
