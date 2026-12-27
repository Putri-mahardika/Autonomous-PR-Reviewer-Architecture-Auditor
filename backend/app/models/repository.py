import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.pull_request import PullRequest
    from app.models.repository_access import RepositoryAccess


class Repository(Base):
    """Tabel repositories: menyimpan repository GitHub yang terhubung untuk dipantau."""

    __tablename__ = "repositories"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # ID repository dari GitHub dipakai sebagai identitas tetap meski repo di-rename/pindah
    github_repo_id: Mapped[int] = mapped_column(
        BigInteger, unique=True, nullable=False, index=True
    )
    # ID instalasi GitHub App (jika repo terhubung lewat GitHub App)
    github_installation_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True, index=True
    )
    # Format owner/repo, contoh: developer01/payment-api
    full_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    default_branch: Mapped[str] = mapped_column(
        String(255), nullable=False, default="main"
    )
    private: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Penanda apakah pemantauan PR otomatis untuk repo ini sedang aktif
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    webhook_configured: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user_accesses: Mapped[list["RepositoryAccess"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )
    pull_requests: Mapped[list["PullRequest"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )
