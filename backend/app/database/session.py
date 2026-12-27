from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

settings = get_settings()

# Engine async PostgreSQL dengan pool_pre_ping agar koneksi terputus otomatis dideteksi
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DB_ECHO,
    pool_pre_ping=True,
)

# Factory pembuat session DB per request / per job worker
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency FastAPI untuk menyediakan session database lalu menutupnya setelah request."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
