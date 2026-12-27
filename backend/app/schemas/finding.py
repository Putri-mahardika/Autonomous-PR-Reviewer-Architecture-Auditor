from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    CommentPublishStatus,
    FindingCategory,
    FindingSeverity,
    FindingSource,
    ResolutionStatus,
    ValidationStatus,
)


class ReviewCommentResponse(BaseModel):
    """Status publikasi komentar inline ke GitHub untuk sebuah finding."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    finding_id: UUID
    github_comment_id: int | None = None
    published_status: CommentPublishStatus | str
    published_at: datetime | None = None
    error_message: str | None = None
    created_at: datetime


class FindingResponse(BaseModel):
    """Detail lengkap satu temuan beserta bukti kode, rekomendasi, dan status komentar."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    review_id: UUID
    file_path: str
    line_number: int = Field(ge=1)
    diff_side: str | None = None
    diff_line: int | None = None
    diff_position: int | None = None
    severity: FindingSeverity | str
    category: FindingCategory | str
    title: str
    description: str
    evidence: str
    recommendation: str
    confidence: float = Field(ge=0.0, le=1.0)
    validation_status: ValidationStatus | str
    resolution_status: ResolutionStatus | str
    source: FindingSource | str
    created_at: datetime
    review_comments: list[ReviewCommentResponse] = []


class FindingListResponse(BaseModel):
    """Daftar findings beserta total datanya."""

    data: list[FindingResponse]
    total: int


class FindingStatusUpdateRequest(BaseModel):
    """User hanya boleh mengubah status tindak lanjut, bukan bukti AI (Section 5.4 F)."""

    resolution_status: Literal["open", "resolved", "ignored"]
