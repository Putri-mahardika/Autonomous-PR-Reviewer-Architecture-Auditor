from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.finding import Finding
from app.models.pull_request import PullRequest
from app.models.repository_access import RepositoryAccess
from app.models.review import Review
from app.schemas.finding import FindingStatusUpdateRequest


async def get_finding_with_access_check(
    db: AsyncSession,
    user_id: UUID,
    finding_id: UUID,
) -> Finding:
    """Memastikan user hanya dapat melihat atau memperbarui finding di repository miliknya."""
    stmt = (
        select(Finding)
        .options(selectinload(Finding.review_comments))
        .join(Review, Review.id == Finding.review_id)
        .join(PullRequest, PullRequest.id == Review.pull_request_id)
        .join(RepositoryAccess, RepositoryAccess.repository_id == PullRequest.repository_id)
        .where(
            Finding.id == finding_id,
            RepositoryAccess.user_id == user_id,
        )
    )
    finding = (await db.execute(stmt)).scalar_one_or_none()
    if finding is None:
        exists = await db.get(Finding, finding_id)
        if exists is None:
            raise NotFoundError("Finding not found", "finding_not_found")
        raise ForbiddenError("You do not have access to this finding", "finding_forbidden")
    return finding


async def list_user_findings(
    db: AsyncSession,
    user_id: UUID,
    *,
    severity: str | None = None,
    category: str | None = None,
    repository_id: UUID | None = None,
    review_status: str | None = None,
    file_path: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Finding], int]:
    """Mengambil seluruh findings lintas PR dengan filter severity/category/repo/file."""
    base_query = (
        select(Finding)
        .join(Review, Review.id == Finding.review_id)
        .join(PullRequest, PullRequest.id == Review.pull_request_id)
        .join(RepositoryAccess, RepositoryAccess.repository_id == PullRequest.repository_id)
        .where(RepositoryAccess.user_id == user_id)
    )
    if severity:
        base_query = base_query.where(Finding.severity == severity)
    if category:
        base_query = base_query.where(Finding.category == category)
    if repository_id:
        base_query = base_query.where(PullRequest.repository_id == repository_id)
    if review_status:
        base_query = base_query.where(Review.status == review_status)
    if file_path:
        base_query = base_query.where(Finding.file_path.ilike(f"%{file_path}%"))

    total = (
        await db.execute(select(func.count()).select_from(base_query.subquery()))
    ).scalar_one()

    result = await db.execute(
        base_query.options(selectinload(Finding.review_comments))
        .order_by(Finding.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all()), int(total)


async def update_finding_resolution_status(
    db: AsyncSession,
    user_id: UUID,
    finding_id: UUID,
    payload: FindingStatusUpdateRequest,
) -> Finding:
    """Memperbarui hanya status tindak lanjut (open/resolved/ignored) tanpa mengubah bukti AI."""
    finding = await get_finding_with_access_check(db, user_id, finding_id)
    finding.resolution_status = payload.resolution_status
    await db.commit()
    await db.refresh(finding)
    return await get_finding_with_access_check(db, user_id, finding_id)
