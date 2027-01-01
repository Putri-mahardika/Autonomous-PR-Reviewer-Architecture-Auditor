import logging
from typing import Any

from arq.connections import ArqRedis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import BadRequestError
from app.github.webhook import is_supported_pull_request_event, pull_state
from app.models.enums import ReviewStatus, WebhookProcessingStatus
from app.models.pull_request import PullRequest
from app.models.repository import Repository
from app.models.review import Review
from app.models.webhook_event import WebhookEvent
from app.schemas.github import WebhookAckResponse
from app.workers.settings import enqueue_review_job

logger = logging.getLogger(__name__)


async def _find_connected_repository(
    db: AsyncSession,
    github_repo_id: int | None,
    full_name: str | None,
) -> Repository | None:
    """Mencari repository terhubung menggunakan github_repo_id (fallback: full_name)."""
    if github_repo_id is not None:
        result = await db.execute(
            select(Repository).where(Repository.github_repo_id == github_repo_id).with_for_update()
        )
        repo = result.scalar_one_or_none()
        return repo
    if full_name:
        result = await db.execute(
            select(Repository).where(Repository.full_name == full_name)
        )
        return result.scalar_one_or_none()
    return None


async def handle_github_webhook(
    db: AsyncSession,
    *,
    delivery_id: str,
    event_type: str,
    payload: dict[str, Any],
    arq_pool: ArqRedis | None,
) -> WebhookAckResponse:
    """Memproses event webhook GitHub dengan idempotency atomik & commit SHA binding.

    Alur sesuai Blueprint Section 5.7 (diagram halaman 71):
    1. Abaikan event/action selain pull_request (opened / synchronize / closed / reopened).
    2. Catat delivery_id secara atomik (constraint UNIQUE mencegah proses ganda saat retry).
    3. Validasi repository terhubung dan aktif.
    4. Simpan/perbarui PullRequest & buat Review yang terikat pada head_sha event.
    5. Masukkan job ke Redis/ARQ lalu segera kembalikan HTTP 202 Accepted.
    """
    settings = get_settings()
    action = str(payload.get("action") or "")

    # Tangani event instalasi GitHub App (created/deleted/added/removed) secara sinkron
    if event_type in ("installation", "installation_repositories"):
        inst_id = (payload.get("installation") or {}).get("id")
        if inst_id is not None:
            repos = (payload.get("repositories") or payload.get("repositories_added")
                     or payload.get("repositories_removed") or [])
            for item in repos:
                repo_id_val = item.get("id")
                if repo_id_val is None:
                    continue
                existing_repo = await _find_connected_repository(
                    db, int(repo_id_val), item.get("full_name")
                )
                if existing_repo is not None:
                    is_removed = (
                        action in ("deleted", "suspend")
                        or (event_type == "installation_repositories" and action == "removed")
                    )
                    if is_removed:
                        existing_repo.github_installation_id = None
                        existing_repo.webhook_configured = False
                    else:
                        existing_repo.github_installation_id = int(inst_id)
            await db.commit()
        return WebhookAckResponse(
            status=WebhookProcessingStatus.PROCESSED.value,
            delivery_id=delivery_id,
            message=f"GitHub App {event_type} ({action}) processed",
        )

    # Langkah 1: Abaikan event di luar scope MVP secara aman
    if not is_supported_pull_request_event(
        event_type,
        action,
        [*settings.WEBHOOK_SUPPORTED_ACTIONS, "closed", "reopened"],
    ):
        logger.info("Ignoring unsupported webhook event=%s action=%s", event_type, action)
        return WebhookAckResponse(
            status=WebhookProcessingStatus.IGNORED.value,
            delivery_id=delivery_id,
            message=f"Event '{event_type}' with action '{action}' is ignored",
        )

    repo_payload = payload.get("repository") or {}
    pr_payload = payload.get("pull_request") or {}
    head_payload = pr_payload.get("head") or {}
    base_payload = pr_payload.get("base") or {}

    pr_number = payload.get("number") or pr_payload.get("number")
    head_sha = head_payload.get("sha")
    if not pr_number or not head_sha:
        raise BadRequestError(
            message="Webhook payload is missing pull request number or head SHA",
            error_code="invalid_webhook_payload",
        )

    # Langkah 2: Pemeriksaan idempotency atomik di PostgreSQL memakai unique delivery_id
    webhook_event = WebhookEvent(
        delivery_id=delivery_id,
        event_type=event_type,
        action=action,
        head_sha=str(head_sha),
        processing_status=WebhookProcessingStatus.RECEIVED.value,
    )
    db.add(webhook_event)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        logger.info("Duplicate webhook delivery ignored delivery_id=%s", delivery_id)
        return WebhookAckResponse(
            status="duplicate",
            delivery_id=delivery_id,
            message="Webhook delivery already processed",
        )

    # Langkah 3: Pastikan repository sudah terdaftar dan diizinkan
    github_repo_id = int(repo_payload["id"]) if repo_payload.get("id") is not None else None
    repo_full_name = repo_payload.get("full_name")
    repository = await _find_connected_repository(db, github_repo_id, repo_full_name)

    if repository is None or not repository.is_active:
        webhook_event.processing_status = WebhookProcessingStatus.IGNORED.value
        webhook_event.error_message = "Repository is not connected or inactive"
        await db.commit()
        return WebhookAckResponse(
            status=WebhookProcessingStatus.IGNORED.value,
            delivery_id=delivery_id,
            message="Repository is not connected or inactive",
        )

    repository.webhook_configured = True
    # Simpan installation ID jika webhook dikirim dari GitHub App
    installation_id = (payload.get("installation") or {}).get("id")
    if installation_id is not None and repository.github_installation_id != int(installation_id):
        repository.github_installation_id = int(installation_id)

    # Langkah 4: Upsert PullRequest dan buat record Review terikat ke head_sha event ini
    pr_result = await db.execute(
        select(PullRequest).where(
            PullRequest.repository_id == repository.id,
            PullRequest.github_pr_number == int(pr_number),
        )
    )
    pr = pr_result.scalar_one_or_none()
    pr_title = str(pr_payload.get("title") or f"Pull Request #{pr_number}")
    pr_author = str((pr_payload.get("user") or {}).get("login") or "unknown")
    pr_state = pull_state(pr_payload, action)
    base_branch = str(base_payload.get("ref") or repository.default_branch)
    head_branch = str(head_payload.get("ref") or "unknown")

    if pr is None:
        pr = PullRequest(
            repository_id=repository.id,
            github_pr_number=int(pr_number),
            title=pr_title,
            author=pr_author,
            state=pr_state,
            base_branch=base_branch,
            head_branch=head_branch,
            head_sha=str(head_sha),
        )
        db.add(pr)
        await db.flush()
    else:
        pr.title = pr_title
        pr.author = pr_author
        pr.state = pr_state
        pr.base_branch = base_branch
        pr.head_branch = head_branch
        pr.head_sha = str(head_sha)

    webhook_event.pull_request_id = pr.id

    if action in ("closed", "reopened") or pr_state != "open":
        webhook_event.processing_status = WebhookProcessingStatus.PROCESSED.value
        await db.commit()
        return WebhookAckResponse(
            status=webhook_event.processing_status,
            delivery_id=delivery_id,
            message=f"Pull request state updated to {pr_state}",
        )

    review = Review(
        pull_request_id=pr.id,
        head_sha=str(head_sha),
        trigger_action=action,
        status=ReviewStatus.RECEIVED.value,
    )
    db.add(review)
    await db.commit()
    await db.refresh(review)

    # Langkah 5: Masukkan job ke Redis/ARQ tanpa menahan respons webhook GitHub
    if arq_pool is not None or get_settings().QUEUE_BACKEND == "qstash":
        try:
            await enqueue_review_job(
                arq_pool,
                repository_id=str(repository.id),
                pull_request_id=str(pr.id),
                review_id=str(review.id),
                head_sha=str(head_sha),
                delivery_id=delivery_id,
            )
            webhook_event.processing_status = WebhookProcessingStatus.QUEUED.value
            review.status = ReviewStatus.QUEUED.value
            await db.commit()
            return WebhookAckResponse(
                status=WebhookProcessingStatus.QUEUED.value,
                delivery_id=delivery_id,
                message="Webhook accepted and review job queued",
            )
        except Exception as exc:
            # Jangan hilangkan data PR/event saat Redis gagal (NFR-04)
            logger.exception("Failed to enqueue webhook review job delivery_id=%s", delivery_id)
            webhook_event.processing_status = WebhookProcessingStatus.FAILED.value
            webhook_event.error_message = f"Queue error: {type(exc).__name__}"
            review.status = ReviewStatus.FAILED.value
            review.error_message = f"Failed to enqueue job: {type(exc).__name__}"
            await db.commit()
            return WebhookAckResponse(
                status=WebhookProcessingStatus.FAILED.value,
                delivery_id=delivery_id,
                message="Webhook recorded but queueing failed; safe to retry",
            )

    webhook_event.processing_status = WebhookProcessingStatus.FAILED.value
    webhook_event.error_message = "Job queue (Redis/ARQ) is unavailable"
    review.status = ReviewStatus.FAILED.value
    review.error_message = "Job queue (Redis/ARQ) is unavailable"
    await db.commit()
    return WebhookAckResponse(
        status=WebhookProcessingStatus.FAILED.value,
        delivery_id=delivery_id,
        message="Webhook recorded but job queue is unavailable",
    )
