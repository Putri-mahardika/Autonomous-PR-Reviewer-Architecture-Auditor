from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Konfigurasi aplikasi backend yang dibaca dari environment variables (.env)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Identitas aplikasi & prefix versioning API
    APP_NAME: str = "Autonomous PR Reviewer & Architecture Auditor"
    ENVIRONMENT: Literal["development", "test", "staging", "production"] = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # Koneksi PostgreSQL async (utama) dan database khusus testing
    DATABASE_URL: str = (
        "postgresql+asyncpg://pr_reviewer:changeme_postgres_password@localhost:5432/pr_reviewer"
    )
    TEST_DATABASE_URL: str = (
        "postgresql+asyncpg://pr_reviewer:changeme_postgres_password@localhost:5432/pr_reviewer_test"
    )
    DB_ECHO: bool = False

    # Koneksi Redis untuk antrean job background (ARQ)
    OPS_MONITOR_TOKEN: str = ""
    QUEUE_BACKEND: Literal["arq","qstash"] = "arq"
    QSTASH_URL: str = "https://qstash.upstash.io"
    QSTASH_CALLBACK_URL: str = ""
    QSTASH_TOKEN: str = ""
    QSTASH_CURRENT_SIGNING_KEY: str = ""
    QSTASH_NEXT_SIGNING_KEY: str = ""
    REDIS_URL: str = "redis://localhost:6379/0"

    # Keamanan session JWT, enkripsi token GitHub (Fernet), dan CORS dashboard
    SECRET_KEY: str = Field(default="dev-only-insecure-secret-change-in-production")
    TOKEN_ENCRYPTION_KEY: str = Field(default="")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # Masa berlaku cookie session: 7 hari
    SESSION_COOKIE_NAME: str = "pr_reviewer_session"
    FRONTEND_URL: str = "http://localhost:3000"
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    # Kredensial OAuth, GitHub App, Webhook HMAC secret, dan akses GitHub REST API
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    GITHUB_OAUTH_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/github/callback"
    GITHUB_APP_ID: str = ""
    GITHUB_APP_SLUG: str = ""
    GITHUB_APP_PRIVATE_KEY: str = ""
    GITHUB_WEBHOOK_SECRET: str = ""
    GITHUB_API_BASE_URL: str = "https://api.github.com"
    GITHUB_API_VERSION: str = "2022-11-28"
    GITHUB_PAT: str = ""  # Opsional untuk eksperimen awal sebelum GitHub App (ADR-08)
    # Trigger webhook PR yang didukung pada MVP (Section 2.9)
    WEBHOOK_SUPPORTED_ACTIONS: list[str] = ["opened", "synchronize"]

    # Konfigurasi provider LLM (MVP fokus 1 provider, bisa diganti via abstraction)
    LLM_PROVIDER: Literal["gemini", "openai", "claude"] = "gemini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""

    # Batas ukuran konteks & retry agar PR besar tidak memicu error token/rate-limit
    MAX_CONTEXT_TOKENS: int = 24000
    MAX_DIFF_FILES: int = 30
    MAX_FILE_BYTES: int = 100_000
    REVIEW_MAX_RETRIES: int = 3

    # Konfigurasi binary & timeout untuk Static Analysis Engine (Phase 4)
    ESLINT_BIN: str = "eslint"
    TSC_BIN: str = "tsc"
    SEMGREP_BIN: str = "semgrep"
    STATIC_ANALYSIS_TIMEOUT: int = 30

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Mendukung input CORS_ORIGINS berbentuk string dipisah koma maupun list JSON."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Mengembalikan instance Settings yang di-cache agar .env tidak dibaca berulang kali."""
    return Settings()
