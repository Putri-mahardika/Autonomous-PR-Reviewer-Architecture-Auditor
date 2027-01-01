import logging

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import get_settings
from app.database.session import engine
from app.workers.qstash_jobs import configured

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])


async def _check_database() -> str:
    """Mengecek apakah PostgreSQL bisa dijangkau dengan query ringan SELECT 1."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return "ok"
    except Exception as exc:
        logger.warning("Database health check failed: %s", type(exc).__name__)
        return "unavailable"


async def _check_redis(request: Request) -> str:
    """Mengecek apakah antrean Redis/ARQ aktif menggunakan ping."""
    arq_pool = getattr(request.app.state, "arq_pool", None)
    if arq_pool is None:
        return "unavailable"
    try:
        await arq_pool.ping()
        return "ok"
    except Exception as exc:
        logger.warning("Redis health check failed: %s", type(exc).__name__)
        return "unavailable"


@router.get("/health")
async def api_health_check(request: Request) -> JSONResponse:
    """Endpoint readiness check resmi (GET /api/v1/health) untuk memantau DB & Redis."""
    settings = get_settings()
    db_status = await _check_database()
    redis_status = await _check_redis(request)

    is_healthy = db_status == "ok" and redis_status == "ok"
    payload = {
        "status": "ok" if is_healthy else "degraded",
        "environment": settings.ENVIRONMENT,
        "database": db_status,
        "redis": redis_status,
    }
    if get_settings().QUEUE_BACKEND == "qstash":
        payload["queue"] = "qstash" if configured() else "unconfigured"
        is_healthy = is_healthy and configured()
        payload["status"] = "ok" if is_healthy else "degraded"
    return JSONResponse(
        status_code=status.HTTP_200_OK if is_healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload,
    )
