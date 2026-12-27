from app.ai.providers.base import LLMProvider
from app.ai.schemas import ReviewResultSchema


class ClaudeProvider(LLMProvider):
    """Placeholder adapter Anthropic Claude untuk ekspansi multi-provider (Section 6.11)."""

    def __init__(self, *, model: str = "claude-3-5-sonnet-latest") -> None:
        self._model = model

    @property
    def model_name(self) -> str:
        return self._model

    async def analyze_code(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> ReviewResultSchema:
        raise NotImplementedError("ClaudeProvider is reserved for post-MVP multi-provider support")
