import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import AccessRole

if TYPE_CHECKING:
    from app.models.repository import Repository
    from app.models.user import User


class RepositoryAccess(Base):
    """Tabel repository_access: penghubung Many-to-Many antara users dan repositories."""

    __tablename__ = "repository_access"
    __table_args__ = (
        # Mencegah pasangan user dan repository yang sama tercatat dua kali
        UniqueConstraint(
            "user_id",
            "repository_id",
            name="uq_repository_access_user_repo",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    repository_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Menentukan hak akses user di dashboard (owner / collaborator)
    access_role: Mapped[str] = mapped_column(
        String(50), nullable=False, default=AccessRole.OWNER.value
    )
    connected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="repository_accesses")
    repository: Mapped["Repository"] = relationship(back_populates="user_accesses")
