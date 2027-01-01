from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analyzer.repository import RepositoryContextPackage
from app.github.client import GitHubClient
from app.models.enums import ReviewStatus, ValidationStatus
from app.models.finding import Finding
from app.models.pull_request import PullRequest
from app.models.review import Review


def complete_context(context: RepositoryContextPackage, file_count: int | None) -> bool:
    """An empty or incomplete diff cannot establish that earlier findings disappeared."""
    return (
        bool(context.changed_files)
        and not context.skipped_files
        and len(context.changed_files) == file_count
        and all(f.content is not None and not f.truncated for f in context.changed_files)
    )


async def publish_pass_if_resolved(
    db: AsyncSession, client: GitHubClient, review: Review, owner: str, repo: str, number: int
) -> bool:
    # Serialize concurrent reruns until the worker commits the final review state.
    current = await db.scalar(
        select(PullRequest.head_sha)
        .where(PullRequest.id == review.pull_request_id)
        .with_for_update()
    )
    if current != review.head_sha:
        return False

    # Compare against the latest completed *different* commit, even if it was clean.
    previous = (
        select(Review.id)
        .where(
            Review.pull_request_id == review.pull_request_id,
            Review.head_sha != review.head_sha,
            Review.created_at < review.created_at,
            Review.status == ReviewStatus.COMPLETED.value,
        )
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    count = await db.scalar(
        select(func.count())
        .select_from(Finding)
        .where(
            Finding.review_id == previous,
            Finding.validation_status == ValidationStatus.VALID.value,
        )
    )
    if not count:
        return False
    body = (
        "✅ **AI Review Passed**\n\n"
        "All previously detected issues appear resolved in the reviewed changes.\n\n"
        f"- Previous findings: {count}\n"
        "- Current findings: 0\n"
        f"- Resolved issues: {count}\n\n"
        f"Reviewed commit `{review.head_sha[:7]}`."
    )
    published = await client.publish_pass_once(owner, repo, number, review.head_sha, body)
    if published:
        review.resolved_count = count
    return published
