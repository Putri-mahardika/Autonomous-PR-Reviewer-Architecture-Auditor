import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import FindingSource, ResolutionStatus, ValidationStatus

if TYPE_CHECKING:
    from app.models.review import Review
    from app.models.review_comment import ReviewComment


class Finding(Base):
    """Tabel findings: menyimpan temuan bug/security/architecture/quality dari AI & static scan."""

    __tablename__ = "findings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    review_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reviews.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    # Nomor baris di file sumber; belum tentu sama dengan posisi baris di GitHub PR diff
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    # Informasi posisi diff tervalidasi agar komentar inline GitHub tepat sasaran
    diff_side: Mapped[str | None] = mapped_column(String(20), nullable=True)
    diff_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    diff_position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # Cuplikan kode nyata sebagai bukti agar temuan AI dapat diverifikasi
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    # Estimasi keyakinan model (0..1), bukan probabilitas terkalibrasi mutlak
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    validation_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=ValidationStatus.VALID.value, index=True
    )
    # Dapat diubah user di dashboard (open / resolved / ignored) tanpa mengubah bukti AI
    resolution_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=ResolutionStatus.OPEN.value, index=True
    )
    source: Mapped[str] = mapped_column(
        String(30), nullable=False, default=FindingSource.AI.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    review: Mapped["Review"] = relationship(back_populates="findings")
    review_comments: Mapped[list["ReviewComment"]] = relationship(
        back_populates="finding", cascade="all, delete-orphan"
    )
