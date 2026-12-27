import secrets

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.core.security import create_access_token
from app.database.session import get_db
from app.github.auth import build_oauth_authorize_url, exchange_code_for_token
from app.models.user import User
from app.schemas.auth import AuthUrlResponse, LogoutResponse, UserResponse
from app.services.auth_service import authenticate_with_github_token

router = APIRouter(prefix="/auth", tags=["Authentication"])

OAUTH_STATE_COOKIE = "github_oauth_state"


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)) -> User:  # noqa: B008
    """Mengambil profil user aktif (tanpa token GitHub)."""
    return current_user


@router.post("/github", response_model=AuthUrlResponse)
async def start_github_oauth(response: Response) -> AuthUrlResponse:
    """Memulai alur GitHub OAuth dengan state cookie acak untuk mencegah serangan CSRF."""
    settings = get_settings()
    state = secrets.token_urlsafe(24)
    authorize_url = build_oauth_authorize_url(state)

    response.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=state,
        httponly=True,
        samesite="lax",
        secure=settings.ENVIRONMENT == "production",
        max_age=600,  # Berlaku 10 menit
    )
    return AuthUrlResponse(authorization_url=authorize_url)


@router.get("/github/callback")
async def github_oauth_callback(
    request: Request,
    code: str = Query(..., min_length=1),
    state: str = Query(..., min_length=1),
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> RedirectResponse:
    """Menerima callback dari GitHub OAuth, membuat session JWT HTTP-only, lalu redirect."""
    settings = get_settings()
    stored_state = request.cookies.get(OAUTH_STATE_COOKIE)
    if not stored_state or not secrets.compare_digest(stored_state, state):
        raise UnauthorizedError("Invalid OAuth state parameter", "invalid_oauth_state")

    github_token = await exchange_code_for_token(code)
    user = await authenticate_with_github_token(db, github_token)
    session_token = create_access_token(subject=str(user.id))

    redirect = RedirectResponse(url=f"{settings.FRONTEND_URL.rstrip('/')}/dashboard")
    redirect.delete_cookie(key=OAUTH_STATE_COOKIE)
    redirect.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=session_token,
        httponly=True,
        samesite="lax",
        secure=settings.ENVIRONMENT == "production",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    return redirect


@router.post("/logout", response_model=LogoutResponse)
async def logout(response: Response) -> LogoutResponse:
    """Mengakhiri session login user dengan menghapus cookie HTTP-only."""
    settings = get_settings()
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME)
    return LogoutResponse(message="Logged out successfully")
