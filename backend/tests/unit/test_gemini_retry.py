from types import SimpleNamespace

import pytest

from app.ai.providers.gemini import GeminiProvider
from app.core.exceptions import AppError


class _FakeTransientError(Exception):
    def __init__(self, status_code: int, message: str = "429 RESOURCE_EXHAUSTED") -> None:
        super().__init__(message)
        self.status_code = status_code


class _FakeModels:
    def __init__(self, outcomes: list[object]) -> None:
        self._outcomes = list(outcomes)
        self.calls = 0

    async def generate_content(self, **_kwargs: object) -> object:
        self.calls += 1
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.mark.asyncio
async def test_gemini_retries_on_rate_limit_and_succeeds() -> None:
    provider = GeminiProvider(api_key="test-key", max_retries=2, retry_base_delay=0.0)
    fake_models = _FakeModels(
        [
            _FakeTransientError(429, "429 RESOURCE_EXHAUSTED"),
            SimpleNamespace(text='{"findings": []}'),
        ]
    )
    provider._client = SimpleNamespace(aio=SimpleNamespace(models=fake_models))  # type: ignore[assignment]

    result = await provider.analyze_code(system_prompt="sys", user_prompt="usr")
    assert result.findings == []
    assert fake_models.calls == 2


@pytest.mark.asyncio
async def test_gemini_stops_immediately_on_non_transient_error() -> None:
    provider = GeminiProvider(api_key="test-key", max_retries=3, retry_base_delay=0.0)
    fake_models = _FakeModels([ValueError("Invalid API key")])
    provider._client = SimpleNamespace(aio=SimpleNamespace(models=fake_models))  # type: ignore[assignment]

    with pytest.raises(AppError) as exc_info:
        await provider.analyze_code(system_prompt="sys", user_prompt="usr")

    assert exc_info.value.error_code == "llm_provider_error"
    assert fake_models.calls == 1
