from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class UserResponse(BaseModel):
    """Data profil user aktif yang dikirim ke dashboard (tanpa token GitHub)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    github_user_id: int
    github_username: str
    email: str | None = None
    avatar_url: str | None = None
    created_at: datetime


class AuthUrlResponse(BaseModel):
    """URL GitHub OAuth untuk memulai proses login."""

    authorization_url: str


class LogoutResponse(BaseModel):
    """Konfirmasi saat session user diakhiri."""

    message: str
