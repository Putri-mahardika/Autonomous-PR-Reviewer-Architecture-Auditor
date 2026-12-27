from app.ai.prompts.code_review import build_review_user_prompt
from app.ai.prompts.system import SYSTEM_REVIEW_PROMPT
from app.ai.providers import get_llm_provider
from app.ai.providers.base import LLMProvider
from app.ai.schemas import ReviewResultSchema
from app.analyzer.repository import RepositoryContextPackage
from app.analyzer.static_analysis import StaticFinding


class AIReviewService:
    """Service utama AI Review Engine yang menghubungkan konteks PR dengan LLMProvider."""

    def __init__(self, provider: LLMProvider | None = None) -> None:
        self.provider = provider or get_llm_provider()

    @property
    def model_name(self) -> str:
        return self.provider.model_name

    async def review_pull_request(
        self,
        context: RepositoryContextPackage,
        static_findings: list[StaticFinding] | None = None,
    ) -> ReviewResultSchema:
        """Mengirim konteks PR + hasil static analysis ke LLM dan mengembalikan temuan Pydantic."""
        if not context.changed_files:
            return ReviewResultSchema(findings=[])

        user_prompt = build_review_user_prompt(context, static_findings=static_findings)
        return await self.provider.analyze_code(
            system_prompt=SYSTEM_REVIEW_PROMPT,
            user_prompt=user_prompt,
        )
