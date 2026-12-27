from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import PullRequestState


class PullRequestResponse(BaseModel):
    """Representasi data Pull Request yang dipantau."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    repository_id: UUID
    github_pr_number: int
    title: str
    author: str
    state: PullRequestState | str
    base_branch: str
    head_branch: str
    head_sha: str
    created_at: datetime
    updated_at: datetime


class PullRequestListResponse(BaseModel):
    """Daftar Pull Request beserta total datanya."""

    data: list[PullRequestResponse]
    total: int
