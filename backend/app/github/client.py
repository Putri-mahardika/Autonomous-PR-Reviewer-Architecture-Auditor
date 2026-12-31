import asyncio
import logging
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.exceptions import (
    AppError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    UnauthorizedError,
)

logger = logging.getLogger(__name__)


class GitHubClient:
    """Client async HTTPX untuk komunikasi dengan GitHub REST API (Blueprint Section 5.8).

    Mendukung timeout, versi API resmi GitHub, penanganan rate limit (429),
    dan retry terbatas dengan exponential backoff untuk error server sementara (5xx).
    """

    def __init__(
        self,
        token: str,
        *,
        base_url: str | None = None,
        api_version: str | None = None,
        timeout: float = 20.0,
        max_retries: int = 3,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.GITHUB_API_BASE_URL).rstrip("/")
        self.api_version = api_version or settings.GITHUB_API_VERSION
        self.timeout = timeout
        self.max_retries = max_retries
        self._transport = transport
        # Header token disimpan internal dan tidak pernah dicetak ke log
        self._token = token

    def _headers(self, accept: str = "application/vnd.github+json") -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": accept,
            "X-GitHub-Api-Version": self.api_version,
        }

    def _map_error_status(self, response: httpx.Response) -> AppError:
        """Memetakan status error HTTP dari GitHub API ke AppError aplikasi."""
        status_code = response.status_code
        if status_code == 401:
            return UnauthorizedError("GitHub token is invalid or expired", "github_unauthorized")
        if status_code == 403:
            remaining = response.headers.get("X-RateLimit-Remaining")
            if remaining == "0":
                return RateLimitError("GitHub API rate limit exceeded", "github_rate_limited")
            return ForbiddenError("Insufficient GitHub repository permissions", "github_forbidden")
        if status_code == 404:
            return NotFoundError("GitHub resource not found", "github_not_found")
        if status_code == 429:
            return RateLimitError("GitHub API rate limit exceeded", "github_rate_limited")
        return AppError(
            message=f"GitHub API error (HTTP {status_code})",
            status_code=502,
            error_code="github_api_error",
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        accept: str = "application/vnd.github+json",
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        retry: bool = True,
    ) -> httpx.Response:
        """Menjalankan request HTTP ke GitHub API dengan retry backoff untuk error sementara."""
        url = f"{self.base_url}{path if path.startswith('/') else f'/{path}'}"
        headers = self._headers(accept=accept)

        async with httpx.AsyncClient(
            timeout=self.timeout,
            transport=self._transport,
        ) as client:
            last_exc: Exception | None = None
            attempts = self.max_retries if retry else 1
            for attempt in range(1, attempts + 1):
                try:
                    response = await client.request(
                        method=method,
                        url=url,
                        headers=headers,
                        params=params,
                        json=json_body,
                    )
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    last_exc = exc
                    if attempt == attempts:
                        break
                    await asyncio.sleep(2 ** (attempt - 1))
                    continue

                # Error client (401/403/404/422) tidak di-retry karena tidak akan berubah
                if response.status_code in (401, 403, 404, 422, 429):
                    raise self._map_error_status(response)

                # Retry terbatas hanya untuk error server sementara (5xx)
                if 500 <= response.status_code < 600:
                    if attempt < attempts:
                        logger.warning(
                            "GitHub API %s returned %s (attempt %s/%s)",
                            path,
                            response.status_code,
                            attempt,
                            self.max_retries,
                        )
                        await asyncio.sleep(2 ** (attempt - 1))
                        continue
                    raise self._map_error_status(response)

                if response.is_error:
                    raise self._map_error_status(response)

                return response

        raise AppError(
            message=f"Failed to reach GitHub API: {type(last_exc).__name__}",
            status_code=502,
            error_code="github_network_error",
        )

    async def get_authenticated_user(self) -> dict[str, Any]:
        """Mengambil profil user GitHub dari token aktif."""
        response = await self._request("GET", "/user")
        return response.json()

    async def get_primary_email(self) -> str | None:
        """Mengambil email utama terverifikasi milik user jika tersedia."""
        try:
            response = await self._request("GET", "/user/emails")
        except AppError:
            return None

        emails = response.json()
        if not isinstance(emails, list):
            return None

        for item in emails:
            if item.get("primary") and item.get("verified"):
                return item.get("email")
        return emails[0].get("email") if emails else None

    async def get_repository(self, owner: str, repo: str) -> dict[str, Any]:
        """Mengambil metadata repository dan sekaligus memvalidasi izin akses user."""
        response = await self._request("GET", f"/repos/{owner}/{repo}")
        return response.json()

    async def list_open_pulls(self, owner: str, repo: str) -> list[dict[str, Any]]:
        results = []
        page = 1
        while True:
            response = await self._request(
                "GET", f"/repos/{owner}/{repo}/pulls",
                params={"state": "open", "per_page": 100, "page": page},
            )
            results.extend(response.json())
            if "next" not in response.links:
                return results
            page += 1

    async def get_pull_request(self, owner: str, repo: str, pull_number: int) -> dict[str, Any]:
        """Mengambil detail Pull Request dari GitHub."""
        response = await self._request("GET", f"/repos/{owner}/{repo}/pulls/{pull_number}")
        return response.json()

    async def get_pull_request_files(
        self,
        owner: str,
        repo: str,
        pull_number: int,
        *,
        per_page: int = 100,
    ) -> list[dict[str, Any]]:
        """Mengambil daftar file yang berubah pada PR (mendukung pagination sederhana)."""
        files: list[dict[str, Any]] = []
        page = 1
        while True:
            response = await self._request(
                "GET",
                f"/repos/{owner}/{repo}/pulls/{pull_number}/files",
                params={"per_page": per_page, "page": page},
            )
            batch = response.json()
            if not isinstance(batch, list) or not batch:
                break
            files.extend(batch)
            if len(batch) < per_page or page >= 5:
                break
            page += 1
        return files

    async def get_pull_request_diff(self, owner: str, repo: str, pull_number: int) -> str:
        """Mengambil raw unified diff dari PR menggunakan header Accept diff resmi GitHub."""
        response = await self._request(
            "GET",
            f"/repos/{owner}/{repo}/pulls/{pull_number}",
            accept="application/vnd.github.diff",
        )
        return response.text

    async def get_file_content(
        self,
        owner: str,
        repo: str,
        path: str,
        ref: str,
    ) -> dict[str, Any]:
        """Mengambil isi file repository terkunci pada commit SHA tertentu (parameter ref)."""
        response = await self._request(
            "GET",
            f"/repos/{owner}/{repo}/contents/{path.lstrip('/')}",
            params={"ref": ref},
        )
        return response.json()

    async def get_commit(self, owner: str, repo: str, ref: str) -> dict[str, Any]:
        """Mengambil informasi detail commit berdasarkan SHA."""
        response = await self._request("GET", f"/repos/{owner}/{repo}/commits/{ref}")
        return response.json()

    async def create_pull_request_review(
        self,
        owner: str,
        repo: str,
        pull_number: int,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Membuat review beserta inline comment pada Pull Request GitHub."""
        response = await self._request(
            "POST",
            f"/repos/{owner}/{repo}/pulls/{pull_number}/reviews",
            json_body=payload,
        )
        return response.json()

    async def publish_pass_once(
        self, owner: str, repo: str, number: int, sha: str, body: str
    ) -> bool:
        """Check GitHub before posting, including after a lost POST response."""
        path = f"/repos/{owner}/{repo}/pulls/{number}/reviews"
        marker = f"<!-- pr-reviewer:passed:{sha} -->"
        page = 1
        while True:
            response = await self._request("GET", path, params={"page": page, "per_page": 100})
            if any(
                item.get("commit_id") == sha and marker in (item.get("body") or "")
                for item in response.json()
            ):
                return False
            if "next" not in response.links:
                break
            page += 1

        latest = await self.get_pull_request(owner, repo, number)
        if latest.get("state") != "open" or (latest.get("head") or {}).get("sha") != sha:
            return False
        await self._request(
            "POST",
            path,
            json_body={"event": "COMMENT", "commit_id": sha, "body": f"{body}\n\n{marker}"},
            retry=False,
        )
        return True
