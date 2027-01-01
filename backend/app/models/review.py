import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import ReviewStatus

if TYPE_CHECKING:
    from app.models.finding import Finding
    from app.models.pull_request import PullRequest


class Review(Base):
    """Tabel reviews: mencatat satu proses analisis AI untuk commit SHA tertentu pada PR."""

    __tablename__ = "reviews"
    __table_args__ = (
        # Mempercepat pencarian riwayat review berdasarkan PR dan commit tertentu
        Index("ix_reviews_pr_head_sha", "pull_request_id", "head_sha"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    pull_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pull_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Mengikat hasil review ke commit spesifik yang dianalisis (mencegah mismatch saat push baru)
    head_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    # Pemicu review: opened, synchronize, atau manual
    trigger_action: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default=ReviewStatus.RECEIVED.value, index=True
    )
    # Nama model LLM yang digunakan pada eksekusi ini (mis. gemini-2.5-flash)
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Null for legacy reviews, zero when no pass was published.
    resolved_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    pull_request: Mapped["PullRequest"] = relationship(back_populates="reviews")
    findings: Mapped[list["Finding"]] = relationship(
        back_populates="review", cascade="all, delete-orphan"
    )
