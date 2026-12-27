from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RepositoryCreate(BaseModel):
    """Request untuk mendaftarkan repository GitHub baru agar dipantau."""

    full_name: str = Field(
        min_length=3,
        max_length=255,
        pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$",
        description="Format nama repository GitHub: owner/repo",
    )


class RepositoryUpdate(BaseModel):
    """Request PATCH untuk mengubah konfigurasi repository yang terhubung."""

    is_active: bool | None = None
    default_branch: str | None = Field(default=None, min_length=1, max_length=255)
    webhook_configured: bool | None = None


class RepositoryResponse(BaseModel):
    """Representasi data repository untuk API response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    github_repo_id: int
    github_installation_id: int | None = None
    full_name: str
    default_branch: str
    private: bool
    is_active: bool
    webhook_configured: bool
    created_at: datetime


class RepositoryListResponse(BaseModel):
    """Daftar repository beserta total datanya."""

    data: list[RepositoryResponse]
    total: int
