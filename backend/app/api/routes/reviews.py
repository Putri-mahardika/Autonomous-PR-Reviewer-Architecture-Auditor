from uuid import UUID

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_arq_pool, get_current_user
from app.database.session import get_db
from app.github.pass_history import get_pass_summary
from app.models.user import User
from app.schemas.finding import FindingListResponse, FindingResponse
from app.schemas.review import (
    ReviewCreateRequest,
    ReviewCreateResponse,
    ReviewListResponse,
    ReviewResponse,
    ReviewStatusResponse,
)
from app.services.review_service import (
    create_manual_review,
    ensure_user_has_review_access,
    list_review_findings,
    list_user_reviews,
)

router = APIRouter(prefix="/reviews", tags=["Reviews"])


@router.post(
    "",
    response_model=ReviewCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def trigger_manual_review(
    payload: ReviewCreateRequest,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
    arq_pool: ArqRedis | None = Depends(get_arq_pool),  # noqa: B008
) -> ReviewCreateResponse:
    """Meminta analisis review manual dari dashboard (jalur tambahan selain webhook)."""
    review = await create_manual_review(db, current_user.id, payload.pull_request_id, arq_pool)
    message = (
        "Review job has been queued"
        if review.status == "queued"
        else "Review recorded but could not be queued"
    )
    return ReviewCreateResponse(
        review_id=review.id,
        status=review.status,
        message=message,
    )


@router.get("", response_model=ReviewListResponse)
async def get_reviews(
    review_status: str | None = Query(default=None, alias="status"),
    repository_id: UUID | None = Query(default=None),  # noqa: B008
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ReviewListResponse:
    """Melihat riwayat seluruh review lintas repository yang dapat diakses user."""
    items, total = await list_user_reviews(
        db,
        current_user.id,
        status=review_status,
        repository_id=repository_id,
        limit=limit,
        offset=offset,
    )
    return ReviewListResponse(
        data=[ReviewResponse.model_validate(item) for item in items],
        total=total,
    )


@router.get("/{review_id}", response_model=ReviewResponse)
async def get_review_detail(
    review_id: UUID,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ReviewResponse:
    """Melihat detail satu eksekusi review berdasarkan ID."""
    review = await ensure_user_has_review_access(db, current_user.id, review_id)
    detail = ReviewResponse.model_validate(review)
    detail.pass_summary = await get_pass_summary(db, review)
    return detail


@router.get("/{review_id}/status", response_model=ReviewStatusResponse)
async def get_review_status(
    review_id: UUID,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ReviewStatusResponse:
    """Endpoint ringan untuk polling status progres review di dashboard Next.js."""
    review = await ensure_user_has_review_access(db, current_user.id, review_id)
    return ReviewStatusResponse.model_validate(review)


@router.get("/{review_id}/findings", response_model=FindingListResponse)
async def get_review_findings(
    review_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> FindingListResponse:
    """Mengambil seluruh temuan (findings) dari satu eksekusi review."""
    items, total = await list_review_findings(
        db,
        current_user.id,
        review_id,
        limit=limit,
        offset=offset,
    )
    return FindingListResponse(
        data=[FindingResponse.model_validate(item) for item in items],
        total=total,
    )
