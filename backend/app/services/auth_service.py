from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import decrypt_token, encrypt_token
from app.github.auth import GITHUB_TOKEN_URL
from app.github.client import GitHubClient
from app.models.user import User


async def authenticate_with_github_token(
    db: AsyncSession,
    credentials: dict,
) -> User:
    """Mengambil profil user dari GitHub lalu membuat/memperbarui record di tabel users.

    Access token GitHub wajib dienkripsi (Fernet) sebelum disimpan ke PostgreSQL.
    """
    github_access_token = credentials["access_token"]
    gh_client = GitHubClient(token=github_access_token)
    profile = await gh_client.get_authenticated_user()
    email = profile.get("email") or await gh_client.get_primary_email()

    github_user_id = int(profile["id"])
    github_username = str(profile["login"])
    avatar_url = profile.get("avatar_url")
    encrypted_token = encrypt_token(github_access_token)

    result = await db.execute(select(User).where(User.github_user_id == github_user_id))
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            github_user_id=github_user_id,
            github_username=github_username,
            email=email,
            avatar_url=avatar_url,
            encrypted_github_token=encrypted_token,
        )
        db.add(user)
    else:
        user.github_username = github_username
        user.email = email
        user.avatar_url = avatar_url
        user.encrypted_github_token = encrypted_token

    save_refresh(user, credentials)
    await db.commit()
    await db.refresh(user)
    return user


def save_refresh(user: User, credentials: dict) -> None:
    now = datetime.now(UTC)
    refresh = credentials.get("refresh_token")
    user.encrypted_refresh_token = encrypt_token(refresh) if refresh else None

    def expiry(key: str) -> datetime | None:
        seconds = credentials.get(key)
        return now + timedelta(seconds=int(seconds)) if seconds is not None else None

    user.github_expires_at = expiry("expires_in")
    user.refresh_expires_at = expiry("refresh_token_expires_in")


def reconnect() -> AppError:
    return AppError("Reconnect GitHub to resume sync.", 409, "github_reconnect_required")


async def rotate(db: AsyncSession, user: User) -> None:
    # GitHub refresh tokens are single-use. Re-read the pair under a row lock.
    previous = user.encrypted_github_token
    locked = await db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked is None or not locked.encrypted_github_token:
        raise reconnect()
    if locked.encrypted_github_token != previous:
        await db.commit()
        return
    if not locked.encrypted_refresh_token or (
        locked.refresh_expires_at and locked.refresh_expires_at <= datetime.now(UTC)
    ):
        raise reconnect()
    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.post(
                GITHUB_TOKEN_URL,
                headers={"Accept": "application/json"},
                data={
                    "grant_type": "refresh_token",
                    "client_id": settings.GITHUB_CLIENT_ID,
                    "client_secret": settings.GITHUB_CLIENT_SECRET,
                    "refresh_token": decrypt_token(locked.encrypted_refresh_token),
                },
            )
            data = response.json()
            if data.get("error") in ("bad_refresh_token", "invalid_grant", "expired_refresh_token"):
                raise reconnect()
            response.raise_for_status()
            if not data.get("access_token") or not data.get("refresh_token"):
                raise ValueError()
    except (httpx.HTTPError, ValueError) as exc:
        raise AppError("GitHub refresh unavailable. Retry sync.", 502) from exc
    locked.encrypted_github_token = encrypt_token(data["access_token"])
    save_refresh(locked, data)
    # Persist rotation independently of subsequent repository operations.
    await db.commit()
