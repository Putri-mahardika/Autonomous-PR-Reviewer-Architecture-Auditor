from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.pull_request import PullRequestListResponse, PullRequestResponse
from app.schemas.repository import (
    RepositoryCreate,
    RepositoryListResponse,
    RepositoryResponse,
    RepositoryUpdate,
)
from app.services.pull_request_service import list_repository_pull_requests
from app.services.repository_service import (
    connect_repository,
    disconnect_repository,
    ensure_user_has_repo_access,
    list_user_repositories,
    sync_repository,
    update_repository,
)

router = APIRouter(prefix="/repositories", tags=["Repositories"])


@router.get("", response_model=RepositoryListResponse)
async def get_repositories(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> RepositoryListResponse:
    """Menampilkan daftar repository yang terhubung dan dapat diakses oleh user aktif."""
    items, total = await list_user_repositories(db, current_user.id, limit=limit, offset=offset)
    return RepositoryListResponse(
        data=[RepositoryResponse.model_validate(item) for item in items],
        total=total,
    )


@router.post("", response_model=RepositoryResponse, status_code=status.HTTP_201_CREATED)
async def add_repository(
    payload: RepositoryCreate,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> RepositoryResponse:
    """Menghubungkan repository GitHub baru setelah memvalidasi izin via GitHub API."""
    repo = await connect_repository(db, current_user, payload)
    return RepositoryResponse.model_validate(repo)


@router.get("/{repository_id}", response_model=RepositoryResponse)
async def get_repository_detail(
    repository_id: UUID,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> RepositoryResponse:
    """Melihat detail satu repository milik user."""
    repo = await ensure_user_has_repo_access(db, current_user.id, repository_id)
    return RepositoryResponse.model_validate(repo)


@router.patch("/{repository_id}", response_model=RepositoryResponse)
async def patch_repository(
    repository_id: UUID,
    payload: RepositoryUpdate,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> RepositoryResponse:
    """Memperbarui konfigurasi repository (misal mengaktifkan/menonaktifkan monitoring)."""
    repo = await update_repository(db, current_user.id, repository_id, payload)
    return RepositoryResponse.model_validate(repo)


@router.delete("/{repository_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_repository(
    repository_id: UUID,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> Response:
    """Melepas repository dari daftar pantauan user."""
    await disconnect_repository(db, current_user.id, repository_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{repository_id}/pull-requests", response_model=PullRequestListResponse)
async def get_repository_pull_requests(
    repository_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> PullRequestListResponse:
    """Mengambil daftar Pull Request dari satu repository terhubung."""
    items, total = await list_repository_pull_requests(
        db,
        current_user.id,
        repository_id,
        limit=limit,
        offset=offset,
    )
    return PullRequestListResponse(
        data=[PullRequestResponse.model_validate(item) for item in items],
        total=total,
    )


@router.post("/{repository_id}/sync", response_model=RepositoryResponse)
async def refresh_repository(
    repository_id: UUID,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> RepositoryResponse:
    return RepositoryResponse.model_validate(await sync_repository(db, current_user, repository_id))
