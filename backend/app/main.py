import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import api_router
from app.core.config import get_settings
from app.core.exceptions import AppError, app_error_handler
from app.core.logging import setup_logging
from app.workers.settings import create_arq_pool

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Lifecycle startup & shutdown FastAPI: logging dan koneksi antrean Redis/ARQ."""
    settings = get_settings()
    setup_logging("DEBUG" if settings.DEBUG else "INFO")

    # Hubungkan ARQ pool saat startup; jika Redis belum aktif (mis. di unit test), catat warning
    app.state.arq_pool = None
    if settings.ENVIRONMENT != "test":
        try:
            app.state.arq_pool = await create_arq_pool()
            logger.info("Connected to Redis ARQ queue")
        except Exception as exc:
            logger.warning("Redis ARQ queue unavailable at startup: %s", type(exc).__name__)

    yield

    if app.state.arq_pool is not None:
        await app.state.arq_pool.aclose()


def create_app() -> FastAPI:
    """Factory function untuk membangun instance FastAPI beserta middleware & routes."""
    settings = get_settings()

    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        docs_url="/docs",       # Dokumentasi interaktif Swagger UI (API-12)
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # Izinkan frontend Next.js mengakses API dengan cookie session (credentials=True)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Daftarkan handler error global agar semua AppError mengembalikan JSON yang rapi
    app.add_exception_handler(AppError, app_error_handler)

    # Daftarkan seluruh endpoint REST API di bawah prefix /api/v1 (API-02)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    @app.get("/health", tags=["Health"])
    async def health_check() -> dict[str, str]:
        """Endpoint sederhana untuk memastikan backend API hidup dan cek status queue."""
        return {
            "status": "ok",
            "environment": settings.ENVIRONMENT,
            "queue_connected": "true" if getattr(app.state, "arq_pool", None) else "false",
        }

    return app


app = create_app()
