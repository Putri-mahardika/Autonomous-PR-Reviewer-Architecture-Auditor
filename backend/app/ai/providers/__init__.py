from app.ai.providers.base import LLMProvider
from app.ai.providers.claude import ClaudeProvider
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.openai import OpenAIProvider
from app.core.config import get_settings


def get_llm_provider() -> LLMProvider:
    """Factory untuk memilih LLM provider aktif berdasarkan konfigurasi LLM_PROVIDER."""
    settings = get_settings()
    if settings.LLM_PROVIDER == "gemini":
        return GeminiProvider()
    if settings.LLM_PROVIDER == "openai":
        return OpenAIProvider()
    return ClaudeProvider()
