from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.core.security import decrypt_token
from app.github.app_auth import get_repo_installation_id, is_github_app_configured
from app.github.client import GitHubClient
from app.models.enums import AccessRole
from app.models.repository import Repository
from app.models.repository_access import RepositoryAccess
from app.models.user import User
from app.schemas.repository import RepositoryCreate, RepositoryUpdate


def _resolve_github_token_for_user(user: User) -> str:
    """Mengambil token GitHub user (atau fallback GITHUB_PAT untuk eksperimen lokal MVP)."""
    if user.encrypted_github_token:
        return decrypt_token(user.encrypted_github_token)
    settings = get_settings()
    if settings.GITHUB_PAT:
        return settings.GITHUB_PAT
    raise BadRequestError(
        message="GitHub account is not connected with an access token",
        error_code="github_not_connected",
    )


async def ensure_user_has_repo_access(
    db: AsyncSession,
    user_id: UUID,
    repository_id: UUID,
) -> Repository:
    """Memastikan user benar-benar memiliki izin akses ke repository tertentu (authorization)."""
    stmt = (
        select(Repository)
        .join(RepositoryAccess, RepositoryAccess.repository_id == Repository.id)
        .where(
            Repository.id == repository_id,
            RepositoryAccess.user_id == user_id,
        )
    )
    repo = (await db.execute(stmt)).scalar_one_or_none()
    if repo is None:
        exists = await db.get(Repository, repository_id)
        if exists is None:
            raise NotFoundError("Repository not found", "repository_not_found")
        raise ForbiddenError("You do not have access to this repository", "repository_forbidden")
    return repo


async def list_user_repositories(
    db: AsyncSession,
    user_id: UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Repository], int]:
    """Mengambil daftar repository yang terhubung dan dapat diakses oleh user aktif."""
    base_query = (
        select(Repository)
        .join(RepositoryAccess, RepositoryAccess.repository_id == Repository.id)
        .where(RepositoryAccess.user_id == user_id)
    )
    total = (
        await db.execute(select(func.count()).select_from(base_query.subquery()))
    ).scalar_one()

    result = await db.execute(
        base_query.order_by(Repository.created_at.desc()).limit(limit).offset(offset)
    )
    return list(result.scalars().all()), int(total)


async def connect_repository(
    db: AsyncSession,
    user: User,
    payload: RepositoryCreate,
) -> Repository:
    """Memvalidasi akses repository lewat GitHub API lalu menyimpannya ke database."""
    owner, repo_name = payload.full_name.split("/", 1)
    token = _resolve_github_token_for_user(user)
    gh_client = GitHubClient(token=token)
    repo_data = await gh_client.get_repository(owner, repo_name)

    github_repo_id = int(repo_data["id"])
    full_name = str(repo_data["full_name"])
    default_branch = str(repo_data.get("default_branch") or "main")
    is_private = bool(repo_data.get("private", False))

    installation_id: int | None = None
    if is_github_app_configured():
        try:
            installation_id = await get_repo_installation_id(owner, repo_name)
        except Exception:
            installation_id = None

    result = await db.execute(
        select(Repository).where(Repository.github_repo_id == github_repo_id)
    )
    repository = result.scalar_one_or_none()

    if repository is None:
        repository = Repository(
            github_repo_id=github_repo_id,
            github_installation_id=installation_id,
            full_name=full_name,
            default_branch=default_branch,
            private=is_private,
            is_active=True,
        )
        db.add(repository)
        await db.flush()
    else:
        repository.full_name = full_name
        repository.default_branch = default_branch
        repository.private = is_private
        repository.is_active = True
        if installation_id is not None:
            repository.github_installation_id = installation_id

    access_result = await db.execute(
        select(RepositoryAccess).where(
            RepositoryAccess.user_id == user.id,
            RepositoryAccess.repository_id == repository.id,
        )
    )
    if access_result.scalar_one_or_none() is None:
        db.add(
            RepositoryAccess(
                user_id=user.id,
                repository_id=repository.id,
                access_role=AccessRole.OWNER.value,
            )
        )

    await db.commit()
    await db.refresh(repository)
    return repository


async def update_repository(
    db: AsyncSession,
    user_id: UUID,
    repository_id: UUID,
    payload: RepositoryUpdate,
) -> Repository:
    """Memperbarui konfigurasi repository yang dimiliki user."""
    repository = await ensure_user_has_repo_access(db, user_id, repository_id)
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(repository, field, value)

    await db.commit()
    await db.refresh(repository)
    return repository


async def disconnect_repository(
    db: AsyncSession,
    user_id: UUID,
    repository_id: UUID,
) -> None:
    """Melepas akses repository milik user (menghapus repo jika tidak ada user lain)."""
    repository = await ensure_user_has_repo_access(db, user_id, repository_id)
    access_result = await db.execute(
        select(RepositoryAccess).where(
            RepositoryAccess.user_id == user_id,
            RepositoryAccess.repository_id == repository.id,
        )
    )
    access = access_result.scalar_one_or_none()
    if access is not None:
        await db.delete(access)
        await db.flush()

    remaining_count = (
        await db.execute(
            select(func.count()).where(RepositoryAccess.repository_id == repository.id)
        )
    ).scalar_one()
    if remaining_count == 0:
        await db.delete(repository)

    await db.commit()
