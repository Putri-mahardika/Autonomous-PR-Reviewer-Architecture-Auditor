import asyncio
import json
import logging

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.ai.providers.base import LLMProvider
from app.ai.schemas import ReviewResultSchema
from app.core.config import get_settings
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)


def _strip_markdown_fences(raw_text: str) -> str:
    """Membersihkan blok ```json ... ``` jika model mengembalikan markdown code fence."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def _is_transient_gemini_error(exc: Exception) -> bool:
    """Mendeteksi error sementara Gemini (429 rate limit, 503/504 overload, timeout)."""
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status_code in {429, 503, 504}:
        return True
    msg = f"{type(exc).__name__} {exc}".lower()
    return any(
        token in msg
        for token in (
            "429",
            "resource_exhausted",
            "rate limit",
            "quota",
            "503",
            "unavailable",
            "overloaded",
            "timeout",
            "timed out",
        )
    )


class GeminiProvider(LLMProvider):
    """Adapter Google Gemini menggunakan SDK resmi google-genai dengan structured JSON output."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        max_retries: int = 3,
        retry_base_delay: float = 2.0,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.GEMINI_API_KEY
        self._model = model or settings.GEMINI_MODEL
        self._max_retries = max(0, max_retries)
        self._retry_base_delay = max(0.0, retry_base_delay)
        if not self._api_key:
            raise AppError(
                message="GEMINI_API_KEY is not configured",
                status_code=500,
                error_code="llm_not_configured",
            )
        self._client = genai.Client(api_key=self._api_key)

    @property
    def model_name(self) -> str:
        return self._model

    async def analyze_code(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> ReviewResultSchema:
        """Memanggil Gemini API secara async dan memvalidasi JSON output via Pydantic."""
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.1,
            response_mime_type="application/json",
            response_schema=ReviewResultSchema,
        )
        response = None
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = await self._client.aio.models.generate_content(
                    model=self._model,
                    contents=user_prompt,
                    config=config,
                )
                break
            except Exception as exc:
                last_exc = exc
                if attempt < self._max_retries and _is_transient_gemini_error(exc):
                    delay = self._retry_base_delay * (2**attempt)
                    logger.warning(
                        "Gemini transient error (%s), retrying in %.1fs (attempt %d/%d)",
                        type(exc).__name__,
                        delay,
                        attempt + 1,
                        self._max_retries,
                    )
                    await asyncio.sleep(delay)
                    continue
                logger.exception("Gemini API call failed")
                raise AppError(
                    message=f"LLM provider error: {type(exc).__name__}",
                    status_code=502,
                    error_code="llm_provider_error",
                ) from exc

        if response is None:
            raise AppError(
                message=f"LLM provider error: {type(last_exc).__name__ if last_exc else 'Unknown'}",
                status_code=502,
                error_code="llm_provider_error",
            )

        raw_text = response.text or ""
        cleaned_json = _strip_markdown_fences(raw_text)
        try:
            return ReviewResultSchema.model_validate_json(cleaned_json)
        except (ValidationError, json.JSONDecodeError) as exc:
            logger.warning("Gemini returned invalid structured JSON: %s", type(exc).__name__)
            raise AppError(
                message="LLM returned output that failed Pydantic schema validation",
                status_code=502,
                error_code="llm_invalid_schema",
            ) from exc
