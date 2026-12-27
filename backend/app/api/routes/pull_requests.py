from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.pull_request import PullRequestResponse
from app.schemas.review import ReviewListResponse, ReviewResponse
from app.services.pull_request_service import (
    ensure_user_has_pr_access,
    list_pull_request_reviews,
)

router = APIRouter(prefix="/pull-requests", tags=["Pull Requests"])


@router.get("/{pr_id}", response_model=PullRequestResponse)
async def get_pull_request_detail(
    pr_id: UUID,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> PullRequestResponse:
    """Melihat detail satu Pull Request yang berada di repository milik user."""
    pr = await ensure_user_has_pr_access(db, current_user.id, pr_id)
    return PullRequestResponse.model_validate(pr)


@router.get("/{pr_id}/reviews", response_model=ReviewListResponse)
async def get_pull_request_reviews(
    pr_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ReviewListResponse:
    """Melihat riwayat seluruh review per commit SHA untuk sebuah Pull Request."""
    items, total = await list_pull_request_reviews(
        db,
        current_user.id,
        pr_id,
        limit=limit,
        offset=offset,
    )
    return ReviewListResponse(
        data=[ReviewResponse.model_validate(item) for item in items],
        total=total,
    )
