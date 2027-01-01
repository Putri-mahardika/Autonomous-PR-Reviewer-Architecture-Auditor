from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError
from app.core.security import encrypt_token
from app.github.client import GitHubClient
from app.models.user import User
from app.services.auth_service import save_refresh


async def connect_github_token(
    db: AsyncSession,
    user: User,
    access_token: str,
) -> User:
    """Memvalidasi token GitHub ke API lalu menyimpannya secara terenkripsi untuk user aktif."""
    gh_client = GitHubClient(token=access_token)
    profile = await gh_client.get_authenticated_user()

    if profile.get("id") != user.github_user_id:
        raise ForbiddenError("Use a token belonging to your signed-in GitHub account.")
    user.github_username = str(profile["login"])
    user.avatar_url = profile.get("avatar_url")
    save_refresh(user, {})
    user.encrypted_github_token = encrypt_token(access_token)

    await db.commit()
    await db.refresh(user)
    return user


async def disconnect_github(db: AsyncSession, user: User) -> User:
    """Menghapus token GitHub tersimpan dari akun user tanpa menghapus riwayat review."""
    save_refresh(user, {})
    user.encrypted_github_token = None
    await db.commit()
    await db.refresh(user)
    return user
