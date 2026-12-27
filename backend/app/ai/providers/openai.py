from app.ai.providers.base import LLMProvider
from app.ai.schemas import ReviewResultSchema


class OpenAIProvider(LLMProvider):
    """Placeholder adapter OpenAI untuk ekspansi multi-provider setelah MVP (Section 6.11)."""

    def __init__(self, *, model: str = "gpt-4o-mini") -> None:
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
        raise NotImplementedError("OpenAIProvider is reserved for post-MVP multi-provider support")
