import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import CommentPublishStatus

if TYPE_CHECKING:
    from app.models.finding import Finding


class ReviewComment(Base):
    """Tabel review_comments: melacak status publikasi komentar inline ke GitHub PR.

    Dipisah dari tabel findings agar temuan valid tetap tersimpan dan tampil di dashboard
    meskipun publikasi komentar ke GitHub API gagal.
    """

    __tablename__ = "review_comments"
    __table_args__ = (
        # Membatasi maksimal 1 komentar berstatus 'published' per finding untuk mencegah duplikat
        Index(
            "uq_review_comments_published_per_finding",
            "finding_id",
            unique=True,
            postgresql_where=text("published_status = 'published'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    finding_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    github_comment_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    published_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=CommentPublishStatus.PENDING.value
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    finding: Mapped["Finding"] = relationship(back_populates="review_comments")
