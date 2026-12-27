from urllib.parse import urlencode

import httpx

from app.core.config import get_settings
from app.core.exceptions import BadRequestError, UnauthorizedError

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"


def build_oauth_authorize_url(state: str) -> str:
    """Membentuk URL login GitHub OAuth beserta parameter state untuk mencegah CSRF."""
    settings = get_settings()
    if not settings.GITHUB_CLIENT_ID:
        raise BadRequestError(
            message="GITHUB_CLIENT_ID is not configured",
            error_code="github_oauth_not_configured",
        )

    params = {
        "client_id": settings.GITHUB_CLIENT_ID,
        "redirect_uri": settings.GITHUB_OAUTH_REDIRECT_URI,
        # Scope minimal: baca identitas/email user dan akses repository yang diotorisasi
        "scope": "read:user user:email repo",
        "state": state,
    }
    return f"{GITHUB_AUTHORIZE_URL}?{urlencode(params)}"


async def exchange_code_for_token(code: str) -> str:
    """Menukar authorization code dari callback GitHub OAuth menjadi access token."""
    settings = get_settings()
    if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
        raise BadRequestError(
            message="GitHub OAuth credentials are not configured",
            error_code="github_oauth_not_configured",
        )

    payload = {
        "client_id": settings.GITHUB_CLIENT_ID,
        "client_secret": settings.GITHUB_CLIENT_SECRET,
        "code": code,
        "redirect_uri": settings.GITHUB_OAUTH_REDIRECT_URI,
    }
    headers = {"Accept": "application/json"}

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(GITHUB_TOKEN_URL, data=payload, headers=headers)
        response.raise_for_status()
        data = response.json()

    access_token = data.get("access_token")
    if not access_token:
        error_desc = data.get("error_description") or data.get("error") or "OAuth exchange failed"
        raise UnauthorizedError(message=str(error_desc), error_code="github_oauth_failed")

    return str(access_token)
