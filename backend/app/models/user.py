import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.repository_access import RepositoryAccess


class User(Base):
    """Tabel users: menyimpan data pengguna yang login lewat GitHub OAuth."""

    __tablename__ = "users"

    # Primary key UUID agar tidak mudah ditebak seperti integer auto-increment
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # ID akun GitHub unik agar satu akun GitHub tidak terdaftar ganda
    github_user_id: Mapped[int] = mapped_column(
        BigInteger, unique=True, nullable=False, index=True
    )
    github_username: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Token GitHub wajib disimpan terenkripsi (Fernet), tidak boleh plaintext (Section 4.7 D)
    encrypted_github_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    encrypted_refresh_token: Mapped[str | None] = mapped_column(Text)
    github_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refresh_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relasi ke daftar repository yang boleh diakses oleh user ini
    repository_accesses: Mapped[list["RepositoryAccess"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
