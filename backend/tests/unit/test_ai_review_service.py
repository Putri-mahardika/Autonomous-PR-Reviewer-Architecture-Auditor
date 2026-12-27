from app.ai.prompts.code_review import build_review_user_prompt
from app.ai.providers.base import LLMProvider
from app.ai.review_service import AIReviewService
from app.ai.schemas import FindingSchema, ReviewResultSchema
from app.analyzer.diff_parser import parse_unified_diff
from app.analyzer.repository import (
    ChangedFileContext,
    RelatedFileContext,
    RepositoryContextPackage,
    add_line_numbers,
)
from app.analyzer.static_analysis import StaticFinding


class FakeLLMProvider(LLMProvider):
    def __init__(self, result: ReviewResultSchema) -> None:
        self._result = result
        self.last_system_prompt = ""
        self.last_user_prompt = ""

    @property
    def model_name(self) -> str:
        return "fake-gemini-model"

    async def analyze_code(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> ReviewResultSchema:
        self.last_system_prompt = system_prompt
        self.last_user_prompt = user_prompt
        return self._result


async def test_ai_review_service_sends_full_context_and_returns_structured_findings() -> None:
    diff_text = (
        "diff --git a/src/a.ts b/src/a.ts\n"
        "index 1111111..2222222 100644\n"
        "--- a/src/a.ts\n"
        "+++ b/src/a.ts\n"
        "@@ -1,2 +1,3 @@\n"
        " export function run(u: any) {\n"
        "+  return u.name;\n"
        " }\n"
    )
    parsed = parse_unified_diff(diff_text)
    ctx = RepositoryContextPackage(
        repository_full_name="dev/app",
        head_sha="commit-123",
        languages=["typescript"],
        parsed_diff=parsed,
        changed_files=[
            ChangedFileContext(
                file_path="src/a.ts",
                language="typescript",
                diff=parsed.supported_files[0],
                content="export function run(u: any) {\n  return u.name;\n}\n",
                numbered_content=add_line_numbers(
                    "export function run(u: any) {\n  return u.name;\n}\n"
                ),
            )
        ],
        related_files=[
            RelatedFileContext(
                file_path="src/user.ts",
                imported_by="src/a.ts",
                content="export interface User { name: string }",
                numbered_content="1: export interface User { name: string }",
            )
        ],
    )
    static_f = StaticFinding(
        file_path="src/a.ts",
        line_number=2,
        severity="high",
        category="bug",
        title="Possible null dereference",
        description="u may be null",
        evidence="return u.name;",
        recommendation="Check u",
        confidence=0.9,
        tool="tsc",
        rule_id="TS2531",
    )

    expected = ReviewResultSchema(
        findings=[
            FindingSchema(
                severity="high",
                category="bug",
                title="Null reference on u.name",
                file_path="src/a.ts",
                line_number=2,
                evidence="return u.name;",
                description="u could be null",
                recommendation="Guard u before accessing name",
                confidence=0.91,
            )
        ]
    )
    provider = FakeLLMProvider(expected)
    service = AIReviewService(provider=provider)

    result = await service.review_pull_request(ctx, static_findings=[static_f])

    assert service.model_name == "fake-gemini-model"
    assert len(result.findings) == 1
    assert "TARGET COMMIT: commit-123" in provider.last_user_prompt
    assert "src/user.ts (imported by src/a.ts)" in provider.last_user_prompt
    assert "Possible null dereference" in build_review_user_prompt(ctx, [static_f])
