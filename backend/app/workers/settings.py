import logging
from typing import Any

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from app.core.config import get_settings
from app.workers.review_worker import process_review_job

logger = logging.getLogger(__name__)


async def ping_worker(_ctx: dict[str, Any]) -> str:
    """Task uji coba untuk memastikan worker ARQ terhubung ke Redis dan aktif."""
    return "pong"


async def create_arq_pool() -> ArqRedis:
    """Membuat koneksi pool ARQ ke Redis untuk memasukkan job dari FastAPI."""
    settings = get_settings()
    return await create_pool(RedisSettings.from_dsn(settings.REDIS_URL))


async def enqueue_review_job(
    pool: ArqRedis | None,
    *,
    repository_id: str,
    pull_request_id: str,
    review_id: str,
    head_sha: str,
    delivery_id: str | None = None,
) -> str | None:
    """Memasukkan job review PR ke antrean Redis melalui ARQ.

    Menggunakan _job_id berbasis review_id agar retry enqueue untuk review yang sama
    tidak membuat dua job ganda di Redis.
    """
    if get_settings().QUEUE_BACKEND == "qstash":
        from app.workers.qstash_jobs import publish

        return await publish(review_id)
    if pool is None:
        raise RuntimeError("Redis unavailable")
    job = await pool.enqueue_job(
        "process_review_job",
        repository_id=repository_id,
        pull_request_id=pull_request_id,
        review_id=review_id,
        head_sha=head_sha,
        delivery_id=delivery_id,
        _job_id=f"review:{review_id}",
    )
    return job.job_id if job is not None else None


async def on_startup(_ctx: dict[str, Any]) -> None:
    logger.info("ARQ review worker started")


async def on_shutdown(_ctx: dict[str, Any]) -> None:
    logger.info("ARQ review worker stopped")


class WorkerSettings:
    """Konfigurasi background worker ARQ yang mengambil antrean job dari Redis."""

    functions = [ping_worker, process_review_job]
    on_startup = on_startup
    on_shutdown = on_shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().REDIS_URL)
    max_jobs = 1
    poll_delay = 15  # Kurangi polling Redis saat antrean kosong
    job_timeout = 300  # Batas waktu maksimal satu job analisis (5 menit)
    max_tries = 3      # Retry terbatas untuk kegagalan sementara pada worker
