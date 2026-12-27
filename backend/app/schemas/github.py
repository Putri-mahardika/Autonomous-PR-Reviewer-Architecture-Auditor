from pydantic import BaseModel, Field


class GitHubConnectRequest(BaseModel):
    """Payload opsional jika user menghubungkan GitHub memakai Personal Access Token."""

    access_token: str = Field(min_length=1)


class GitHubStatusResponse(BaseModel):
    """Status koneksi akun GitHub & GitHub App saat ini (tanpa membocorkan token)."""

    connected: bool
    github_username: str | None = None
    token_configured: bool = False
    github_app_configured: bool = False
    github_app_install_url: str | None = None


class WebhookAckResponse(BaseModel):
    """Respons cepat HTTP 202 Accepted untuk webhook GitHub (NFR-01)."""

    status: str
    delivery_id: str
    message: str
