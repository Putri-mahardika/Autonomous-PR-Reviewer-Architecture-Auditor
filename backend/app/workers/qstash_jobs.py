"""Deliver only review IDs. All GitHub coordinates come from the database."""

import asyncio
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ValidationError
from qstash import Receiver
from qstash.errors import SignatureError
from sqlalchemy import select, update

from app.core.config import get_settings
from app.database.session import AsyncSessionLocal
from app.models.pull_request import PullRequest
from app.models.review import Review
from app.workers.review_worker import process_review_job

router = APIRouter()


class Job(BaseModel):
    review_id: UUID


def configured() -> bool:
    s = get_settings()
    return all(
        (
            s.QSTASH_TOKEN,
            s.QSTASH_CURRENT_SIGNING_KEY,
            s.QSTASH_NEXT_SIGNING_KEY,
            s.QSTASH_CALLBACK_URL.startswith("https://"),
            s.QSTASH_URL.startswith("https://"),
        )
    )


async def publish(review_id: str) -> str:
    s = get_settings()
    if not configured():
        raise RuntimeError("QStash configuration incomplete")
    async with httpx.AsyncClient(timeout=5) as client:
        response = await client.post(
            f"{s.QSTASH_URL.rstrip('/')}/v2/publish/{s.QSTASH_CALLBACK_URL}",
            headers={
                "Authorization": f"Bearer {s.QSTASH_TOKEN}",
                "Upstash-Deduplication-Id": review_id,
                "Upstash-Retries": "2",
                "Upstash-Timeout": "290s",
            },
            json={"review_id": review_id},
        )
        response.raise_for_status()
        return response.json()["messageId"]


@router.post("/jobs/review", include_in_schema=False)
async def receive(request: Request) -> dict:
    s = get_settings()
    if s.QUEUE_BACKEND != "qstash" or not configured():
        raise HTTPException(503, "Queue unavailable")
    try:
        body = (await request.body()).decode()
        Receiver(s.QSTASH_CURRENT_SIGNING_KEY, s.QSTASH_NEXT_SIGNING_KEY).verify(
            signature=request.headers.get("Upstash-Signature", ""),
            body=body,
            url=s.QSTASH_CALLBACK_URL,
        )
    except (SignatureError, UnicodeError, TypeError):
        raise HTTPException(401, "Invalid delivery signature") from None
    try:
        job = Job.model_validate_json(body)
    except ValidationError:
        raise HTTPException(400, "Malformed job") from None
    async with AsyncSessionLocal() as db:
        review = await db.scalar(select(Review).where(Review.id == job.review_id).with_for_update())
        if review is None:
            raise HTTPException(404, "Unknown review")
        if review.status == "received":
            raise HTTPException(503, "Waiting for enqueue confirmation")
        if review.status not in ("queued",):
            return {"status": "duplicate"}
        pr = await db.get(PullRequest, review.pull_request_id)
        args = dict(
            repository_id=str(pr.repository_id),
            pull_request_id=str(pr.id),
            review_id=str(review.id),
            head_sha=review.head_sha,
        )
        review.status = "analyzing"
        await db.commit()
    try:
        async with asyncio.timeout(260):
            return await process_review_job({}, **args)
    except Exception as exc:
        # Do not retry a potentially published GitHub comment.
        async with AsyncSessionLocal() as db:
            await db.execute(
                update(Review)
                .where(Review.id == job.review_id, Review.status != "completed")
                .values(status="failed", error_message=type(exc).__name__)
            )
            await db.commit()
        raise HTTPException(500, "Review failed") from None
