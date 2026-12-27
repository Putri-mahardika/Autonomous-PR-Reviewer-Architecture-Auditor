from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import encrypt_token
from app.github.client import GitHubClient
from app.models.user import User


async def authenticate_with_github_token(
    db: AsyncSession,
    github_access_token: str,
) -> User:
    """Mengambil profil user dari GitHub lalu membuat/memperbarui record di tabel users.

    Access token GitHub wajib dienkripsi (Fernet) sebelum disimpan ke PostgreSQL.
    """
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

    await db.commit()
    await db.refresh(user)
    return user
