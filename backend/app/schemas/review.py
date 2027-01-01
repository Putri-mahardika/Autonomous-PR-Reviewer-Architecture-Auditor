from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import ReviewStatus


class ReviewCreateRequest(BaseModel):
    """Request manual dari dashboard untuk menjadwalkan ulang analisis PR."""

    pull_request_id: UUID


class ReviewCreateResponse(BaseModel):
    """Respons saat job review berhasil dimasukkan ke antrean (status awal: queued)."""

    review_id: UUID
    status: ReviewStatus | str
    message: str


class ReviewStatusResponse(BaseModel):
    """Ringkasan progres review untuk kebutuhan polling di frontend dashboard."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    pull_request_id: UUID
    head_sha: str
    status: ReviewStatus | str
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None


class PassSummary(BaseModel):
    previous_findings: int
    current_findings: int = 0
    resolved_issues: int


class ReviewResponse(BaseModel):
    """Detail lengkap satu eksekusi review berdasarkan commit SHA tertentu."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    pull_request_id: UUID
    head_sha: str
    trigger_action: str
    pass_summary: PassSummary | None = None
    status: ReviewStatus | str
    model_name: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    error_message: str | None = None


class ReviewListResponse(BaseModel):
    """Daftar riwayat review beserta total datanya."""

    data: list[ReviewResponse]
    total: int
