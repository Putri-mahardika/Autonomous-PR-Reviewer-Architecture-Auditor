from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.finding import (
    FindingListResponse,
    FindingResponse,
    FindingStatusUpdateRequest,
)
from app.services.finding_service import (
    get_finding_with_access_check,
    list_user_findings,
    update_finding_resolution_status,
)

router = APIRouter(prefix="/findings", tags=["Findings"])


@router.get("", response_model=FindingListResponse)
async def get_findings(
    severity: str | None = Query(default=None),
    category: str | None = Query(default=None),
    repository_id: UUID | None = Query(default=None),  # noqa: B008
    review_status: str | None = Query(default=None),
    file_path: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> FindingListResponse:
    """Mengambil kumpulan findings lintas PR dengan dukungan filter halaman Findings."""
    items, total = await list_user_findings(
        db,
        current_user.id,
        severity=severity,
        category=category,
        repository_id=repository_id,
        review_status=review_status,
        file_path=file_path,
        limit=limit,
        offset=offset,
    )
    return FindingListResponse(
        data=[FindingResponse.model_validate(item) for item in items],
        total=total,
    )


@router.get("/{finding_id}", response_model=FindingResponse)
async def get_finding_detail(
    finding_id: UUID,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> FindingResponse:
    """Melihat detail satu temuan beserta bukti kode dan status komentar GitHub."""
    finding = await get_finding_with_access_check(db, current_user.id, finding_id)
    return FindingResponse.model_validate(finding)


@router.patch("/{finding_id}", response_model=FindingResponse)
async def patch_finding_status(
    finding_id: UUID,
    payload: FindingStatusUpdateRequest,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> FindingResponse:
    """Mengubah status tindak lanjut temuan (open/resolved/ignored) tanpa mengubah bukti AI."""
    finding = await update_finding_resolution_status(db, current_user.id, finding_id, payload)
    return FindingResponse.model_validate(finding)
