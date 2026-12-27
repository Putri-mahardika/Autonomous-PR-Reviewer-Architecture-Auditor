import json
from typing import Any

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_arq_pool
from app.core.config import get_settings
from app.core.exceptions import BadRequestError
from app.database.session import get_db
from app.github.webhook import verify_github_signature
from app.schemas.github import WebhookAckResponse
from app.services.webhook_service import handle_github_webhook

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


@router.post(
    "/github",
    response_model=WebhookAckResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def receive_github_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    arq_pool: ArqRedis | None = Depends(get_arq_pool),  # noqa: B008
) -> WebhookAckResponse:
    """Menerima webhook dari GitHub, memverifikasi HMAC SHA-256, lalu antrekan job.

    Mengembalikan HTTP 202 Accepted dengan cepat agar GitHub tidak timeout menunggu AI.
    """
    settings = get_settings()

    # Wajib membaca raw body sebelum JSON parsing agar perhitungan HMAC SHA-256 akurat
    raw_body = await request.body()
    signature_header = request.headers.get("X-Hub-Signature-256")
    verify_github_signature(raw_body, signature_header, settings.GITHUB_WEBHOOK_SECRET)

    event_type = request.headers.get("X-GitHub-Event") or ""
    delivery_id = request.headers.get("X-GitHub-Delivery") or ""
    if not event_type or not delivery_id:
        raise BadRequestError(
            message="Missing X-GitHub-Event or X-GitHub-Delivery header",
            error_code="missing_webhook_headers",
        )

    try:
        payload: dict[str, Any] = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BadRequestError(
            message="Webhook body must be valid UTF-8 JSON",
            error_code="invalid_webhook_json",
        ) from exc

    if not isinstance(payload, dict):
        raise BadRequestError(
            message="Webhook JSON payload must be an object",
            error_code="invalid_webhook_payload",
        )

    return await handle_github_webhook(
        db,
        delivery_id=delivery_id,
        event_type=event_type,
        payload=payload,
        arq_pool=arq_pool,
    )
