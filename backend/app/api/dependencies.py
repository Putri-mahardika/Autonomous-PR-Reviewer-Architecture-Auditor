from uuid import UUID

import jwt
from arq.connections import ArqRedis
from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models.user import User


def _extract_session_token(request: Request) -> str | None:
    """Mengambil JWT session dari header Authorization Bearer atau cookie HTTP-only."""
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.removeprefix("Bearer ").strip()
        if token:
            return token

    settings = get_settings()
    return request.cookies.get(settings.SESSION_COOKIE_NAME)


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> User:
    """Dependency autentikasi untuk endpoint privat dashboard dan API."""
    token = _extract_session_token(request)
    if not token:
        raise UnauthorizedError("Authentication token is missing", "missing_token")

    try:
        payload = decode_access_token(token)
        subject = payload.get("sub")
        user_id = UUID(str(subject))
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise UnauthorizedError("Invalid or expired authentication token", "invalid_token") from exc

    user = await db.get(User, user_id)
    if user is None:
        raise UnauthorizedError("User account not found", "user_not_found")

    return user


def get_arq_pool(request: Request) -> ArqRedis | None:
    """Mengambil pool ARQ Redis dari app.state (bernilai None jika Redis belum tersambung)."""
    return getattr(request.app.state, "arq_pool", None)
