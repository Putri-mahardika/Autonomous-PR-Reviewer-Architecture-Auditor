from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, BadRequestError, ForbiddenError, NotFoundError
from app.core.security import decrypt_token
from app.github.app_auth import (
    clear_installation_token_cache,
    get_installation_access_token,
    get_repo_installation_id,
    is_github_app_configured,
)
from app.github.client import GitHubClient
from app.github.webhook import pull_state
from app.models.enums import AccessRole
from app.models.pull_request import PullRequest
from app.models.repository import Repository
from app.models.repository_access import RepositoryAccess
from app.models.user import User
from app.schemas.repository import RepositoryCreate, RepositoryUpdate
from app.services.auth_service import reconnect, rotate


def _resolve_github_token_for_user(user: User) -> str:
    """Mengambil token GitHub user (atau fallback GITHUB_PAT untuk eksperimen lokal MVP)."""
    if user.encrypted_github_token:
        return decrypt_token(user.encrypted_github_token)
    settings = get_settings()
    if settings.ENVIRONMENT == "development" and settings.GITHUB_PAT:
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
    total = (await db.execute(select(func.count()).select_from(base_query.subquery()))).scalar_one()

    result = await db.execute(
        base_query.order_by(Repository.created_at.desc()).limit(limit).offset(offset)
    )
    return list(result.scalars().all()), int(total)


def require_manager(user: User, metadata: dict) -> None:
    # Public read access alone must never grant dashboard ownership.
    if (metadata.get("owner") or {}).get("id") == user.github_user_id:
        return
    if not (metadata.get("permissions") or {}).get("admin"):
        raise ForbiddenError("Only repository owners or admins can connect and sync.")


async def installation_for(full_name: str) -> int | None:
    if not is_github_app_configured():
        return None
    try:
        owner, name = full_name.split("/", 1)
        return await get_repo_installation_id(owner, name)
    except (httpx.HTTPError, NotFoundError) as exc:
        raise AppError("GitHub could not verify installation. Retry sync.", 502) from exc


async def import_open_pulls(db: AsyncSession, repo: Repository, client: GitHubClient) -> None:
    owner, name = repo.full_name.split("/", 1)
    # Preserve newer webhook writes if a push arrives during pagination.
    started = await db.scalar(select(func.clock_timestamp()))
    pulls = await client.list_open_pulls(owner, name)
    # Missing from the open list does not distinguish closed from merged.
    tracked = await db.scalars(
        select(PullRequest.github_pr_number).where(
            PullRequest.repository_id == repo.id, PullRequest.state == "open"
        )
    )
    missing = set(tracked) - {item["number"] for item in pulls}
    for number in sorted(missing):
        pulls.append(await client.get_pull_request(owner, name, number))
    # Serialize writes with webhook processing after fetching remote pages.
    await db.scalar(select(Repository.id).where(Repository.id == repo.id).with_for_update())
    rows = [
        dict(
            repository_id=repo.id,
            github_pr_number=pr["number"],
            title=pr["title"][:500],
            author=(pr.get("user") or {}).get("login") or "unknown",
            base_branch=pr["base"]["ref"],
            head_branch=pr["head"]["ref"],
            head_sha=pr["head"]["sha"],
            state=pull_state(pr),
        )
        for pr in {item["number"]: item for item in pulls}.values()
    ]
    for offset in range(0, len(rows), 100):
        stmt = insert(PullRequest).values(rows[offset : offset + 100])
        keys = ("title", "author", "base_branch", "head_branch", "head_sha", "state")
        changed = {key: stmt.excluded[key] for key in keys}
        await db.execute(
            stmt.on_conflict_do_update(
                constraint="uq_pull_requests_repo_pr_number",
                set_={**changed, "updated_at": func.clock_timestamp()},
                where=(PullRequest.updated_at <= started)
                & or_(
                    *(
                        getattr(PullRequest, key).is_distinct_from(value)
                        for key, value in changed.items()
                    )
                ),
            )
        )


async def sync_repository(db: AsyncSession, user: User, repository_id: UUID) -> Repository:
    repo = await ensure_user_has_repo_access(db, user.id, repository_id)
    owner, name = repo.full_name.split("/", 1)
    metadata = await user_repository(db, user, owner, name)
    require_manager(user, metadata)
    if metadata["id"] != repo.github_repo_id:
        raise ForbiddenError("Repository identity changed. Reconnect the repository.")
    installation = await installation_for(repo.full_name)
    if installation != repo.github_installation_id:
        repo.webhook_configured = False
        repo.github_installation_id = installation
    if installation:
        await sync_installed(db, repo, installation)
    await db.commit()
    await db.refresh(repo)
    return repo


async def connect_repository(
    db: AsyncSession,
    user: User,
    payload: RepositoryCreate,
) -> Repository:
    """Memvalidasi akses repository lewat GitHub API lalu menyimpannya ke database."""
    owner, repo_name = payload.full_name.split("/", 1)
    repo_data = await user_repository(db, user, owner, repo_name)

    github_repo_id = int(repo_data["id"])
    full_name = str(repo_data["full_name"])
    default_branch = str(repo_data.get("default_branch") or "main")
    is_private = bool(repo_data.get("private", False))

    require_manager(user, repo_data)
    installation_id = await installation_for(full_name)

    result = await db.execute(select(Repository).where(Repository.github_repo_id == github_repo_id))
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
        if installation_id != repository.github_installation_id:
            repository.webhook_configured = False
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

    if installation_id:
        await sync_installed(db, repository, installation_id)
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


async def user_repository(db: AsyncSession, user: User, owner: str, name: str) -> dict:
    rotated = False
    if user.github_expires_at and user.github_expires_at <= datetime.now(UTC) + timedelta(
        minutes=2
    ):
        await rotate(db, user)
        rotated = True
    while True:
        client = GitHubClient(token=_resolve_github_token_for_user(user))
        try:
            return await client.get_repository(owner, name)
        except AppError as exc:
            if exc.error_code != "github_unauthorized":
                raise
            if rotated:
                raise reconnect() from exc
            await rotate(db, user)
            rotated = True


async def sync_installed(db: AsyncSession, repo: Repository, installation: int) -> None:
    for attempt in range(2):
        try:
            token = await get_installation_access_token(installation)
            await import_open_pulls(db, repo, GitHubClient(token=token))
            return
        except AppError as exc:
            if exc.status_code != 401:
                raise
            if attempt:
                raise AppError("GitHub App authentication failed. Retry sync.", 502) from exc
            clear_installation_token_cache()
