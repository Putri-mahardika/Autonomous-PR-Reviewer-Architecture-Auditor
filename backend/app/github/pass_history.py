"""Recover pre-migration passes only from a matching GitHub bot review."""

import asyncio
import logging
import re
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.github.app_auth import get_installation_access_token
from app.github.client import GitHubClient
from app.models.finding import Finding
from app.models.pull_request import PullRequest
from app.models.repository import Repository
from app.models.review import Review
from app.schemas.review import PassSummary

logger = logging.getLogger(__name__)


def matching_count(item: dict, review: Review, slug: str) -> int | None:
    author = item.get("user") or {}
    body = item.get("body") or ""
    if (
        author.get("type") != "Bot"
        or author.get("login") != f"{slug}[bot]"
        or item.get("commit_id") != review.head_sha
        or f"<!-- pr-reviewer:passed:{review.head_sha} -->" not in body
        or not review.completed_at
        or not item.get("submitted_at")
    ):
        return None
    submitted = datetime.fromisoformat(item["submitted_at"])
    start = review.started_at or review.created_at
    if not start - timedelta(seconds=2) <= submitted <= review.completed_at + timedelta(seconds=2):
        return None
    match = re.search(
        r"- Previous findings: ([1-9][0-9]{0,8})\n- Current findings: 0\n- Resolved issues: \1\b",
        body,
    )
    return int(match[1]) if match else None


async def legacy_count(db: AsyncSession, review: Review) -> int | None:
    slug = get_settings().GITHUB_APP_SLUG
    if not slug or not review.completed_at:
        return None
    if await db.scalar(select(Finding.id).where(Finding.review_id == review.id).limit(1)):
        return None
    row = (
        await db.execute(
            select(Repository, PullRequest.github_pr_number)
            .join(PullRequest, PullRequest.repository_id == Repository.id)
            .where(PullRequest.id == review.pull_request_id)
        )
    ).first()
    if not row or not row[0].github_installation_id:
        return None
    repo, number = row
    token = await get_installation_access_token(repo.github_installation_id)
    client = GitHubClient(token)
    page = 1
    while True:
        res = await client._request(
            "GET",
            f"/repositories/{repo.github_repo_id}/pulls/{number}/reviews",
            params={"page": page, "per_page": 100},
            retry=False,
        )
        for item in res.json():
            count = matching_count(item, review, slug)
            if count:
                return count
        if "next" not in res.links:
            return None
        page += 1


async def get_pass_summary(db: AsyncSession, review: Review) -> PassSummary | None:
    if review.status != "completed":
        return None
    count = getattr(review, "resolved_count", None)
    if count is None:
        try:
            async with asyncio.timeout(8):
                count = await legacy_count(db, review)
        except (AppError, httpx.HTTPError, TimeoutError, ValueError):
            logger.warning("Unable to verify legacy review %s", review.id)
            return None
        if count:
            review.resolved_count = count
            await db.commit()
    if not count:
        return None
    return PassSummary(previous_findings=count, resolved_issues=count)
