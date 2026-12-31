import time
from datetime import UTC, datetime

import httpx
import jwt

from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError

# Cache in-memory installation access token agar tidak meminta token baru di setiap request
_INSTALLATION_TOKEN_CACHE: dict[int, tuple[str, float]] = {}


def is_github_app_configured() -> bool:
    """Memeriksa apakah kredensial GitHub App (App ID & Private Key) sudah dikonfigurasi."""
    settings = get_settings()
    return bool(settings.GITHUB_APP_ID.strip() and settings.GITHUB_APP_PRIVATE_KEY.strip())


def get_github_app_install_url() -> str | None:
    """Mengembalikan URL instalasi GitHub App jika GITHUB_APP_SLUG sudah diisi."""
    settings = get_settings()
    slug = settings.GITHUB_APP_SLUG.strip()
    if not slug:
        return None
    return f"https://github.com/apps/{slug}/installations/new"


def _normalize_private_key(raw_key: str) -> str:
    """Mengubah literal `\\n` dari environment variable menjadi newline PEM yang valid."""
    return raw_key.strip().replace("\\n", "\n")


def create_app_jwt(
    *,
    app_id: str | None = None,
    private_key: str | None = None,
) -> str:
    """Membuat JWT berdurasi pendek (9 menit) bertanda tangan RS256 untuk autentikasi GitHub App."""
    settings = get_settings()
    resolved_app_id = (app_id if app_id is not None else settings.GITHUB_APP_ID).strip()
    resolved_key = _normalize_private_key(
        private_key if private_key is not None else settings.GITHUB_APP_PRIVATE_KEY
    )

    if not resolved_app_id or not resolved_key:
        raise AppError(
            message="GitHub App credentials (GITHUB_APP_ID / GITHUB_APP_PRIVATE_KEY) missing",
            status_code=500,
            error_code="github_app_not_configured",
        )

    now = int(time.time())
    payload = {
        "iat": now - 60,  # Toleransi clock skew 60 detik sesuai dokumentasi GitHub
        "exp": now + (9 * 60),
        "iss": resolved_app_id,
    }
    return jwt.encode(payload, resolved_key, algorithm="RS256")


def clear_installation_token_cache() -> None:
    """Membersihkan cache installation token (berguna saat testing)."""
    _INSTALLATION_TOKEN_CACHE.clear()


async def get_installation_access_token(
    installation_id: int,
    *,
    app_id: str | None = None,
    private_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    """Mengambil Installation Access Token GitHub App (dengan caching hingga mendekati expired)."""
    cached = _INSTALLATION_TOKEN_CACHE.get(installation_id)
    now_ts = time.time()
    if cached is not None and cached[1] - 60 > now_ts:
        return cached[0]

    settings = get_settings()
    app_jwt = create_app_jwt(app_id=app_id, private_key=private_key)
    url = (
        f"{settings.GITHUB_API_BASE_URL.rstrip('/')}"
        f"/app/installations/{installation_id}/access_tokens"
    )
    headers = {
        "Authorization": f"Bearer {app_jwt}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": settings.GITHUB_API_VERSION,
    }

    async with httpx.AsyncClient(timeout=15.0, transport=transport) as client:
        response = await client.post(url, headers=headers)

    if response.status_code >= 400:
        raise AppError(
            message=f"Failed to obtain GitHub App installation token (HTTP {response.status_code})",
            status_code=502,
            error_code="github_app_token_error",
        )

    data = response.json()
    token = str(data["token"])
    expires_at_raw = data.get("expires_at")
    if isinstance(expires_at_raw, str):
        expires_dt = datetime.fromisoformat(expires_at_raw.replace("Z", "+00:00"))
        expires_ts = expires_dt.astimezone(UTC).timestamp()
    else:
        expires_ts = now_ts + 3600

    _INSTALLATION_TOKEN_CACHE[installation_id] = (token, expires_ts)
    return token


async def get_repo_installation_id(
    owner: str,
    repo: str,
    *,
    app_id: str | None = None,
    private_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int | None:
    """Mengecek apakah GitHub App sudah ter-install pada repository dan mengembalikan ID-nya."""
    if not (app_id or get_settings().GITHUB_APP_ID) or not (
        private_key or get_settings().GITHUB_APP_PRIVATE_KEY
    ):
        return None

    settings = get_settings()
    app_jwt = create_app_jwt(app_id=app_id, private_key=private_key)
    url = f"{settings.GITHUB_API_BASE_URL.rstrip('/')}/repos/{owner}/{repo}/installation"
    headers = {
        "Authorization": f"Bearer {app_jwt}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": settings.GITHUB_API_VERSION,
    }

    async with httpx.AsyncClient(timeout=15.0, transport=transport) as client:
        response = await client.get(url, headers=headers)

    if response.status_code == 404:
        return None
    if response.status_code >= 400:
        raise NotFoundError(
            message=f"Could not query GitHub App installation (HTTP {response.status_code})",
            error_code="github_app_installation_error",
        )

    data = response.json()
    if data.get("suspended_at"):
        return None
    inst_id = data.get("id")
    return int(inst_id) if inst_id is not None else None
