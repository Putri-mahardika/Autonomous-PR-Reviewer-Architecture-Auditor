import logging
from uuid import UUID

from arq.connections import ArqRedis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.enums import ReviewStatus
from app.models.finding import Finding
from app.models.pull_request import PullRequest
from app.models.repository_access import RepositoryAccess
from app.models.review import Review
from app.services.pull_request_service import ensure_user_has_pr_access
from app.workers.settings import enqueue_review_job

logger = logging.getLogger(__name__)


async def ensure_user_has_review_access(
    db: AsyncSession,
    user_id: UUID,
    review_id: UUID,
) -> Review:
    """Memastikan user hanya dapat melihat review dari repository yang diizinkan."""
    stmt = (
        select(Review)
        .join(PullRequest, PullRequest.id == Review.pull_request_id)
        .join(RepositoryAccess, RepositoryAccess.repository_id == PullRequest.repository_id)
        .where(
            Review.id == review_id,
            RepositoryAccess.user_id == user_id,
        )
    )
    review = (await db.execute(stmt)).scalar_one_or_none()
    if review is None:
        exists = await db.get(Review, review_id)
        if exists is None:
            raise NotFoundError("Review not found", "review_not_found")
        raise ForbiddenError("You do not have access to this review", "review_forbidden")
    return review


async def create_manual_review(
    db: AsyncSession,
    user_id: UUID,
    pull_request_id: UUID,
    arq_pool: ArqRedis | None,
) -> Review:
    """Membuat record review baru secara manual dari dashboard lalu memasukkannya ke queue."""
    pr = await ensure_user_has_pr_access(db, user_id, pull_request_id)

    review = Review(
        pull_request_id=pr.id,
        head_sha=pr.head_sha,
        trigger_action="manual",
        status=ReviewStatus.RECEIVED.value,
    )
    db.add(review)
    await db.commit()
    await db.refresh(review)

    if arq_pool is not None or get_settings().QUEUE_BACKEND == "qstash":
        try:
            await enqueue_review_job(
                arq_pool,
                repository_id=str(pr.repository_id),
                pull_request_id=str(pr.id),
                review_id=str(review.id),
                head_sha=pr.head_sha,
                delivery_id=None,
            )
            review.status = ReviewStatus.QUEUED.value
            await db.commit()
            await db.refresh(review)
        except Exception as exc:
            logger.exception("Failed to enqueue manual review job review_id=%s", review.id)
            review.status = ReviewStatus.FAILED.value
            review.error_message = f"Failed to enqueue job: {type(exc).__name__}"
            await db.commit()
            await db.refresh(review)
    else:
        review.status = ReviewStatus.FAILED.value
        review.error_message = "Job queue (Redis/ARQ) is unavailable"
        await db.commit()
        await db.refresh(review)

    return review


async def list_user_reviews(
    db: AsyncSession,
    user_id: UUID,
    *,
    status: str | None = None,
    repository_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Review], int]:
    """Mengambil daftar review dari seluruh repository yang dapat diakses oleh user."""
    base_query = (
        select(Review)
        .join(PullRequest, PullRequest.id == Review.pull_request_id)
        .join(RepositoryAccess, RepositoryAccess.repository_id == PullRequest.repository_id)
        .where(RepositoryAccess.user_id == user_id)
    )
    if status:
        base_query = base_query.where(Review.status == status)
    if repository_id:
        base_query = base_query.where(PullRequest.repository_id == repository_id)

    total = (
        await db.execute(select(func.count()).select_from(base_query.subquery()))
    ).scalar_one()

    result = await db.execute(
        base_query.order_by(Review.created_at.desc()).limit(limit).offset(offset)
    )
    return list(result.scalars().all()), int(total)


async def list_review_findings(
    db: AsyncSession,
    user_id: UUID,
    review_id: UUID,
    *,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[Finding], int]:
    """Mengambil daftar temuan beserta status komentar inline untuk satu review."""
    await ensure_user_has_review_access(db, user_id, review_id)

    base_query = select(Finding).where(Finding.review_id == review_id)
    total = (
        await db.execute(select(func.count()).select_from(base_query.subquery()))
    ).scalar_one()

    result = await db.execute(
        base_query.options(selectinload(Finding.review_comments))
        .order_by(Finding.created_at.asc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all()), int(total)
