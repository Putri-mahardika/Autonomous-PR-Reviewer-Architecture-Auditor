from abc import ABC, abstractmethod

from app.ai.schemas import ReviewResultSchema


class LLMProvider(ABC):
    """Interface abstrak untuk provider LLM agar mudah diganti tanpa mengubah logika review."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Nama model aktif yang dicatat ke tabel reviews.model_name."""

    @abstractmethod
    async def analyze_code(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> ReviewResultSchema:
        """Mengirim prompt ke LLM dan mengembalikan hasil tervalidasi Pydantic."""
