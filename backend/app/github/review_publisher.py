import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.github.client import GitHubClient
from app.models.enums import CommentPublishStatus, ValidationStatus
from app.models.finding import Finding
from app.models.review_comment import ReviewComment

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class PublishResult:
    """Ringkasan hasil publikasi komentar inline ke GitHub PR."""

    published_count: int = 0
    skipped_already_published: int = 0
    failed_count: int = 0
    github_review_id: int | None = None


def format_inline_comment_body(finding: Finding) -> str:
    """Memformat isi inline comment GitHub PR sesuai contoh tampilan Blueprint Section 3.3 G."""
    severity_label = finding.severity.upper()
    category_label = finding.category.capitalize()
    return (
        f"**[{severity_label}] {category_label} — {finding.title}**\n\n"
        f"{finding.description}\n\n"
        f"**Evidence:**\n"
        f"```\n{finding.evidence}\n```\n\n"
        f"**Recommendation:**\n"
        f"{finding.recommendation}\n\n"
        f"<sub>Confidence: {finding.confidence:.2f} · Autonomous PR Reviewer</sub>"
    )


def build_review_summary(findings: list[Finding], commit_sha: str) -> str:
    """Membuat ringkasan review yang ditampilkan pada header review GitHub PR."""
    if not findings:
        return (
            f"Automated review completed for commit `{commit_sha[:7]}`.\n\n"
            "No validated issues found on the changed lines."
        )

    counts: dict[str, int] = {}
    for item in findings:
        counts[item.severity] = counts.get(item.severity, 0) + 1

    breakdown = ", ".join(f"{sev.capitalize()}: {cnt}" for sev, cnt in sorted(counts.items()))
    return (
        f"### Autonomous PR Reviewer Summary (`{commit_sha[:7]}`)\n\n"
        f"Found **{len(findings)}** validated issue(s) ({breakdown})."
    )


async def publish_inline_review(
    client: GitHubClient,
    *,
    owner: str,
    repo: str,
    pull_number: int,
    commit_sha: str,
    summary_body: str,
    comments: list[dict[str, Any]],
) -> dict[str, Any]:
    """Memanggil GitHub Pull Requests Review API untuk mengirim batch inline comments."""
    payload: dict[str, Any] = {
        "commit_id": commit_sha,
        "event": "COMMENT",
        "body": summary_body,
        "comments": comments,
    }
    return await client.create_pull_request_review(
        owner=owner,
        repo=repo,
        pull_number=pull_number,
        payload=payload,
    )


async def _get_already_published_finding_ids(
    db: AsyncSession,
    finding_ids: list[UUID],
) -> set[UUID]:
    """Mengambil ID finding yang sudah memiliki komentar berstatus 'published' (idempotency)."""
    if not finding_ids:
        return set()
    stmt = select(ReviewComment.finding_id).where(
        ReviewComment.finding_id.in_(finding_ids),
        ReviewComment.published_status == CommentPublishStatus.PUBLISHED.value,
    )
    result = await db.execute(stmt)
    return set(result.scalars().all())


async def publish_validated_findings(
    db: AsyncSession,
    client: GitHubClient,
    *,
    owner: str,
    repo: str,
    pull_number: int,
    commit_sha: str,
    findings: list[Finding],
) -> PublishResult:
    """Memublikasikan findings tervalidasi ke GitHub PR secara idempoten.

    - Hanya memublikasikan finding dengan `validation_status == 'valid'` dan lokasi diff valid.
    - Melewati finding yang sudah pernah dipublikasikan agar retry tidak mengirim komentar ganda.
    - Menyimpan status `published` atau `failed` ke tabel `review_comments`.
    """
    eligible = [
        f
        for f in findings
        if f.validation_status == ValidationStatus.VALID.value
        and f.diff_line is not None
        and f.diff_line >= 1
    ]
    if not eligible:
        return PublishResult()

    already_published = await _get_already_published_finding_ids(
        db, [f.id for f in eligible]
    )
    to_publish = [f for f in eligible if f.id not in already_published]
    skipped_count = len(eligible) - len(to_publish)

    if not to_publish:
        return PublishResult(skipped_already_published=skipped_count)

    comments_payload: list[dict[str, Any]] = [
        {
            "path": f.file_path,
            "line": f.diff_line,
            "side": f.diff_side or "RIGHT",
            "body": format_inline_comment_body(f),
        }
        for f in to_publish
    ]
    summary_body = build_review_summary(to_publish, commit_sha)

    try:
        gh_response = await publish_inline_review(
            client,
            owner=owner,
            repo=repo,
            pull_number=pull_number,
            commit_sha=commit_sha,
            summary_body=summary_body,
            comments=comments_payload,
        )
    except AppError as exc:
        logger.warning(
            "Failed to publish GitHub review for %s/%s#%s@%s: %s",
            owner,
            repo,
            pull_number,
            commit_sha[:7],
            exc.message,
        )
        for f in to_publish:
            db.add(
                ReviewComment(
                    finding_id=f.id,
                    published_status=CommentPublishStatus.FAILED.value,
                    error_message=exc.message,
                )
            )
        await db.commit()
        return PublishResult(
            skipped_already_published=skipped_count,
            failed_count=len(to_publish),
        )

    raw_review_id = gh_response.get("id")
    github_review_id = int(raw_review_id) if raw_review_id is not None else None
    now = datetime.now(UTC)

    for f in to_publish:
        db.add(
            ReviewComment(
                finding_id=f.id,
                github_comment_id=github_review_id,
                published_status=CommentPublishStatus.PUBLISHED.value,
                published_at=now,
            )
        )
    await db.commit()

    return PublishResult(
        published_count=len(to_publish),
        skipped_already_published=skipped_count,
        github_review_id=github_review_id,
    )
