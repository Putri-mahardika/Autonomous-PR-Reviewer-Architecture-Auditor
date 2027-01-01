import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.review_service import AIReviewService
from app.analyzer.finding_validator import FindingValidator, ValidatedFinding
from app.analyzer.repository import RepositoryContextBuilder
from app.analyzer.static_analysis import StaticAnalysisEngine
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import decrypt_token
from app.database.session import AsyncSessionLocal
from app.github.app_auth import get_installation_access_token, is_github_app_configured
from app.github.client import GitHubClient
from app.github.pass_review import complete_context, publish_pass_if_resolved
from app.github.review_publisher import publish_validated_findings
from app.models.enums import ReviewStatus, ValidationStatus
from app.models.finding import Finding
from app.models.pull_request import PullRequest
from app.models.repository import Repository
from app.models.repository_access import RepositoryAccess
from app.models.review import Review
from app.models.user import User

logger = logging.getLogger(__name__)


async def _set_review_status(
    review: Review,
    status: ReviewStatus,
    *,
    error_message: str | None = None,
) -> None:
    """Memperbarui status lifecycle review beserta timestamp mulai/selesai."""
    review.status = status.value
    now = datetime.now(UTC)
    if status == ReviewStatus.ANALYZING and review.started_at is None:
        review.started_at = now
    if status in (ReviewStatus.COMPLETED, ReviewStatus.FAILED):
        review.completed_at = now
    if error_message is not None:
        review.error_message = error_message


async def _resolve_repo_github_token(db: AsyncSession, repository: Repository) -> str:
    """Memilih token GitHub: prioritaskan GitHub App Installation Token, lalu OAuth/PAT."""
    if is_github_app_configured():
        if not repository.github_installation_id:
            raise AppError("Install the GitHub App before reviewing.", 403)
        return await get_installation_access_token(repository.github_installation_id)

    stmt = (
        select(User.encrypted_github_token)
        .join(RepositoryAccess, RepositoryAccess.user_id == User.id)
        .where(
            RepositoryAccess.repository_id == repository.id,
            User.encrypted_github_token.isnot(None),
        )
        .limit(1)
    )
    encrypted = (await db.execute(stmt)).scalar_one_or_none()
    if encrypted:
        return decrypt_token(encrypted)

    settings = get_settings()
    if settings.GITHUB_PAT:
        return settings.GITHUB_PAT

    raise AppError(
        message="No GitHub token configured for this repository",
        status_code=401,
        error_code="github_token_missing",
    )


async def _persist_findings(
    db: AsyncSession,
    review_id: UUID,
    validated_items: list[ValidatedFinding],
) -> list[Finding]:
    """Menyimpan findings hasil validasi secara idempoten (tidak menduplikasi saat retry)."""
    existing_result = await db.execute(
        select(Finding).where(Finding.review_id == review_id)
    )
    existing = list(existing_result.scalars().all())
    if existing:
        return existing

    created: list[Finding] = []
    for item in validated_items:
        finding = Finding(
            review_id=review_id,
            file_path=item.file_path,
            line_number=item.line_number,
            diff_side=item.diff_side,
            diff_line=item.diff_line,
            diff_position=item.diff_position,
            severity=item.severity,
            category=item.category,
            title=item.title,
            description=item.description,
            evidence=item.evidence,
            recommendation=item.recommendation,
            confidence=item.confidence,
            validation_status=item.validation_status,
            source=item.source,
        )
        db.add(finding)
        created.append(finding)

    await db.commit()
    for finding in created:
        await db.refresh(finding)
    return created


async def process_review_job(
    _ctx: dict[str, Any],
    *,
    repository_id: str,
    pull_request_id: str,
    review_id: str,
    head_sha: str,
    delivery_id: str | None = None,
) -> dict[str, str]:
    """Job worker ARQ yang menjalankan pipeline penuh review PR secara asynchronous.

    Lifecycle: RECEIVED -> QUEUED -> ANALYZING -> VALIDATING -> PUBLISHING -> COMPLETED / FAILED.
    Menjamin setiap review terikat pada `head_sha` dan memeriksa ulang SHA sebelum publish.
    """
    logger.info(
        "Starting review job review_id=%s repo_id=%s pr_id=%s head_sha=%s delivery_id=%s",
        review_id,
        repository_id,
        pull_request_id,
        head_sha,
        delivery_id,
    )

    review_uuid = UUID(review_id)
    pr_uuid = UUID(pull_request_id)
    repo_uuid = UUID(repository_id)

    async with AsyncSessionLocal() as db:
        review = await db.get(Review, review_uuid)
        if review is None:
            logger.error("Review record not found for review_id=%s", review_id)
            return {"status": "missing_review", "review_id": review_id}

        # Idempotency guard: jika review sudah completed, jangan proses ulang
        if review.status == ReviewStatus.COMPLETED.value:
            logger.info("Review %s already completed; skipping duplicate job", review_id)
            return {"status": "already_completed", "review_id": review_id}

        pr = await db.scalar(select(PullRequest).where(PullRequest.id == pr_uuid))
        repo = await db.scalar(select(Repository).where(Repository.id == repo_uuid))
        if pr is None or repo is None:
            await _set_review_status(
                review,
                ReviewStatus.FAILED,
                error_message="Pull request or repository record not found",
            )
            await db.commit()
            return {"status": "failed", "review_id": review_id}

        # Validasi konsistensi commit SHA sebelum memulai analisis (Section 4.7 B)
        if review.head_sha != head_sha:
            await _set_review_status(
                review,
                ReviewStatus.FAILED,
                error_message="Job head_sha does not match review target head_sha",
            )
            await db.commit()
            return {"status": "sha_mismatch", "review_id": review_id}

        try:
            owner, repo_name = repo.full_name.split("/", 1)
            github_token = await _resolve_repo_github_token(db, repo)
            gh_client = GitHubClient(token=github_token)

            # 1. ANALYZING: ambil PR diff & konteks repository terkunci di head_sha
            await _set_review_status(review, ReviewStatus.ANALYZING)
            await db.commit()

            raw_diff = await gh_client.get_pull_request_diff(
                owner, repo_name, pr.github_pr_number
            )
            context_builder = RepositoryContextBuilder(gh_client)
            context = await context_builder.build_context(
                owner=owner,
                repo=repo_name,
                head_sha=head_sha,
                raw_diff=raw_diff,
            )

            static_engine = StaticAnalysisEngine()
            static_findings = await static_engine.analyze_context(
                context, only_changed_lines=True
            )

            ai_service = AIReviewService()
            review.model_name = ai_service.model_name
            ai_result = await ai_service.review_pull_request(
                context, static_findings=static_findings
            )

            # 2. VALIDATING: jalankan 7-layer FindingValidator dan simpan findings ke DB
            await _set_review_status(review, ReviewStatus.VALIDATING)
            await db.commit()

            validator = FindingValidator()
            validation_report = validator.validate(
                context=context,
                expected_head_sha=head_sha,
                ai_findings=ai_result.findings,
                static_findings=static_findings,
            )

            all_to_store = (
                validation_report.valid_findings + validation_report.needs_review_findings
            )
            stored_findings = await _persist_findings(db, review.id, all_to_store)

            # 3. PUBLISHING: cek ulang head SHA PR di DB & GitHub sebelum kirim komentar
            await db.refresh(pr)
            live_pr = await gh_client.get_pull_request(owner, repo_name, pr.github_pr_number)
            live_head_sha = str((live_pr.get("head") or {}).get("sha") or pr.head_sha)

            if live_head_sha != head_sha or pr.head_sha != head_sha:
                logger.info(
                    "PR %s moved from %s to %s; skipping inline comment publication",
                    pr.id,
                    head_sha,
                    live_head_sha,
                )
                await _set_review_status(review, ReviewStatus.COMPLETED)
                await db.commit()
                return {"status": "completed_stale_sha", "review_id": review_id}

            valid_db_findings = [
                f for f in stored_findings if f.validation_status == ValidationStatus.VALID.value
            ]
            if valid_db_findings:
                await _set_review_status(review, ReviewStatus.PUBLISHING)
                await db.commit()

                await publish_validated_findings(
                    db,
                    gh_client,
                    owner=owner,
                    repo=repo_name,
                    pull_number=pr.github_pr_number,
                    commit_sha=head_sha,
                    findings=valid_db_findings,
                )

            elif (
                not stored_findings
                and not all_to_store
                and not validation_report.rejected_findings
                and "findings" in ai_result.model_fields_set
                and complete_context(context, live_pr.get("changed_files"))
            ):
                await _set_review_status(review, ReviewStatus.PUBLISHING)
                await db.commit()
                await publish_pass_if_resolved(
                    db, gh_client, review, owner, repo_name, pr.github_pr_number
                )

            review.resolved_count = getattr(review, "resolved_count", None) or 0
            # 4. COMPLETED
            await _set_review_status(review, ReviewStatus.COMPLETED)
            await db.commit()
            return {"status": ReviewStatus.COMPLETED.value, "review_id": review_id}

        except Exception as exc:
            logger.exception("Review job failed review_id=%s", review_id)
            await db.rollback()
            review = await db.get(Review, review_uuid)
            if review is not None:
                await _set_review_status(
                    review,
                    ReviewStatus.FAILED,
                    error_message=f"{type(exc).__name__}: {exc}",
                )
                await db.commit()
            raise
