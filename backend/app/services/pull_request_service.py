from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.pull_request import PullRequest
from app.models.repository_access import RepositoryAccess
from app.models.review import Review
from app.services.repository_service import ensure_user_has_repo_access


async def ensure_user_has_pr_access(
    db: AsyncSession,
    user_id: UUID,
    pr_id: UUID,
) -> PullRequest:
    """Memastikan user memiliki akses ke repository pemilik Pull Request tersebut."""
    stmt = (
        select(PullRequest)
        .join(RepositoryAccess, RepositoryAccess.repository_id == PullRequest.repository_id)
        .where(
            PullRequest.id == pr_id,
            RepositoryAccess.user_id == user_id,
        )
    )
    pr = (await db.execute(stmt)).scalar_one_or_none()
    if pr is None:
        exists = await db.get(PullRequest, pr_id)
        if exists is None:
            raise NotFoundError("Pull request not found", "pull_request_not_found")
        raise ForbiddenError("You do not have access to this pull request", "pr_forbidden")
    return pr


async def list_repository_pull_requests(
    db: AsyncSession,
    user_id: UUID,
    repository_id: UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[PullRequest], int]:
    """Mengambil daftar PR dari satu repository setelah verifikasi hak akses."""
    await ensure_user_has_repo_access(db, user_id, repository_id)

    base_query = select(PullRequest).where(PullRequest.repository_id == repository_id)
    total = (await db.execute(select(func.count()).select_from(base_query.subquery()))).scalar_one()

    result = await db.execute(
        base_query.order_by(PullRequest.updated_at.desc(), PullRequest.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all()), int(total)


async def list_pull_request_reviews(
    db: AsyncSession,
    user_id: UUID,
    pr_id: UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Review], int]:
    """Mengambil riwayat review per commit untuk satu Pull Request."""
    await ensure_user_has_pr_access(db, user_id, pr_id)

    base_query = select(Review).where(Review.pull_request_id == pr_id)
    total = (await db.execute(select(func.count()).select_from(base_query.subquery()))).scalar_one()

    result = await db.execute(
        base_query.order_by(Review.created_at.desc()).limit(limit).offset(offset)
    )
    return list(result.scalars().all()), int(total)
