import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import PullRequestState

if TYPE_CHECKING:
    from app.models.repository import Repository
    from app.models.review import Review
    from app.models.webhook_event import WebhookEvent


class PullRequest(Base):
    """Tabel pull_requests: menyimpan informasi Pull Request pada suatu repository."""

    __tablename__ = "pull_requests"
    __table_args__ = (
        # Nomor PR yang sama hanya boleh ada satu kali dalam satu repository
        UniqueConstraint(
            "repository_id",
            "github_pr_number",
            name="uq_pull_requests_repo_pr_number",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    repository_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    github_pr_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    author: Mapped[str] = mapped_column(String(255), nullable=False)
    state: Mapped[str] = mapped_column(
        String(50), nullable=False, default=PullRequestState.OPEN.value
    )
    base_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    head_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    # Commit SHA terbaru yang diketahui pada PR (berbeda dari reviews.head_sha per eksekusi)
    head_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    repository: Mapped["Repository"] = relationship(back_populates="pull_requests")
    webhook_events: Mapped[list["WebhookEvent"]] = relationship(
        back_populates="pull_request"
    )
    reviews: Mapped[list["Review"]] = relationship(
        back_populates="pull_request", cascade="all, delete-orphan"
    )
