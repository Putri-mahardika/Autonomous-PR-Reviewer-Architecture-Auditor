from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.github.app_auth import get_github_app_install_url, is_github_app_configured
from app.models.user import User
from app.schemas.github import GitHubConnectRequest, GitHubStatusResponse
from app.services.github_service import connect_github_token, disconnect_github

router = APIRouter(prefix="/github", tags=["GitHub Integration"])


@router.post("/connect", response_model=GitHubStatusResponse)
async def connect_github(
    payload: GitHubConnectRequest,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> GitHubStatusResponse:
    """Menyimpan token GitHub terenkripsi setelah divalidasi ke GitHub API."""
    user = await connect_github_token(db, current_user, payload.access_token)
    return GitHubStatusResponse(
        connected=bool(user.encrypted_github_token),
        github_username=user.github_username,
        token_configured=bool(user.encrypted_github_token),
        github_app_configured=is_github_app_configured(),
        github_app_install_url=get_github_app_install_url(),
    )


@router.get("/status", response_model=GitHubStatusResponse)
async def github_status(
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> GitHubStatusResponse:
    """Melihat status koneksi GitHub user saat ini tanpa membocorkan token."""
    connected = bool(current_user.encrypted_github_token)
    return GitHubStatusResponse(
        connected=connected,
        github_username=current_user.github_username,
        token_configured=connected,
        github_app_configured=is_github_app_configured(),
        github_app_install_url=get_github_app_install_url(),
    )


@router.delete("/disconnect", response_model=GitHubStatusResponse)
async def disconnect_github_account(
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> GitHubStatusResponse:
    """Memutus koneksi token GitHub dari akun user aktif."""
    user = await disconnect_github(db, current_user)
    return GitHubStatusResponse(
        connected=False,
        github_username=user.github_username,
        token_configured=False,
        github_app_configured=is_github_app_configured(),
        github_app_install_url=get_github_app_install_url(),
    )
