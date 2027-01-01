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


@router.get("/ops/check", include_in_schema=False)
async def check_services(request: Request) -> JSONResponse:
    """Private, read-only checks. Never return provider payloads or credentials."""
    import asyncio
    import secrets
    from urllib.parse import quote

    import httpx

    settings = get_settings()
    token = settings.OPS_MONITOR_TOKEN
    if not token or not secrets.compare_digest(
        request.headers.get("authorization", "").encode(), f"Bearer {token}".encode()
    ):
        return JSONResponse({"detail": "Unauthorized"}, status_code=401)

    async def neon():
        async with engine.connect() as conn:
            size = await conn.scalar(text("SELECT pg_database_size(current_database())"))
            stalled = await conn.scalar(
                text(
                    "SELECT count(*) FROM reviews WHERE status NOT IN ('completed','failed') "
                    "AND created_at < now() - interval '15 minutes'"
                )
            )
            failed = await conn.scalar(
                text(
                    "SELECT count(*) FROM reviews WHERE status='failed' "
                    "AND created_at > now() - interval '24 hours'"
                )
            )
        return {"bytes": size, "stalled": stalled, "failed": failed}

    async def redis():
        pool = request.app.state.arq_pool
        await pool.ping()
        return {"keys": await pool.dbsize()}

    async def qstash():
        if not configured() or settings.QUEUE_BACKEND != "qstash":
            return {"error": "configuration"}
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                settings.QSTASH_URL.rstrip("/") + "/v2/dlq",
                params={"count": 10},
                headers={"Authorization": "Bearer " + settings.QSTASH_TOKEN},
            )
            response.raise_for_status()
            return {"dead_letters": len(response.json()["messages"])}

    async def gemini():
        model = quote(settings.GEMINI_MODEL.removeprefix("models/"), safe="")
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                "https://generativelanguage.googleapis.com/v1beta/models/" + model,
                headers={"x-goog-api-key": settings.GEMINI_API_KEY},
            )
            response.raise_for_status()
            if "generateContent" not in response.json()["supportedGenerationMethods"]:
                return {"error": "unsupported"}
            return {"model_access": True}

    async def probe(fn):
        try:
            async with asyncio.timeout(14):
                return await fn()
        except httpx.HTTPStatusError as exc:
            return {"error": str(exc.response.status_code)}
        except Exception:
            return {"error": "unavailable"}

    checks = {"Neon": neon, "Redis": redis, "QStash": qstash, "Gemini": gemini}
    results = await asyncio.gather(*(probe(fn) for fn in checks.values()))
    return JSONResponse(
        dict(zip(checks, results, strict=True)), headers={"Cache-Control": "no-store"}
    )
