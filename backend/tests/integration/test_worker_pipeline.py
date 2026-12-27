import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.ai.schemas import FindingSchema, ReviewResultSchema
from app.analyzer.diff_parser import parse_unified_diff
from app.analyzer.repository import (
    ChangedFileContext,
    RepositoryContextPackage,
    add_line_numbers,
)
from app.core.exceptions import AppError
from app.github.review_publisher import publish_validated_findings
from app.models.enums import CommentPublishStatus, ReviewStatus, ValidationStatus
from app.models.finding import Finding
from app.workers.review_worker import process_review_job


def _make_finding(
    *,
    validation_status: str = ValidationStatus.VALID.value,
    diff_line: int | None = 2,
) -> Finding:
    return Finding(
        id=uuid.uuid4(),
        review_id=uuid.uuid4(),
        file_path="src/a.ts",
        line_number=2,
        diff_side="RIGHT",
        diff_line=diff_line,
        diff_position=2,
        severity="high",
        category="bug",
        title="Possible null dereference",
        description="u may be null",
        evidence="return u.name;",
        recommendation="Check u before accessing name",
        confidence=0.92,
        validation_status=validation_status,
        source="ai",
    )


async def test_publish_validated_findings_skips_already_published_for_idempotency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Memastikan finding yang sudah berstatus 'published' tidak dikirim ulang ke GitHub."""
    f_already = _make_finding()
    f_new = _make_finding()

    monkeypatch.setattr(
        "app.github.review_publisher._get_already_published_finding_ids",
        AsyncMock(return_value={f_already.id}),
    )

    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()

    gh_client = AsyncMock()
    gh_client.create_pull_request_review = AsyncMock(return_value={"id": 998877})

    result = await publish_validated_findings(
        db,
        gh_client,
        owner="developer01",
        repo="payment-api",
        pull_number=24,
        commit_sha="abc123sha",
        findings=[f_already, f_new],
    )

    assert result.published_count == 1
    assert result.skipped_already_published == 1
    assert result.github_review_id == 998877

    sent_payload = gh_client.create_pull_request_review.await_args.kwargs["payload"]
    assert sent_payload["commit_id"] == "abc123sha"
    assert len(sent_payload["comments"]) == 1
    assert db.add.call_count == 1
    saved_comment = db.add.call_args.args[0]
    assert saved_comment.finding_id == f_new.id
    assert saved_comment.published_status == CommentPublishStatus.PUBLISHED.value


async def test_publish_validated_findings_records_failure_without_losing_finding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Memastikan kegagalan GitHub API tercatat sebagai 'failed' di review_comments."""
    f1 = _make_finding()
    monkeypatch.setattr(
        "app.github.review_publisher._get_already_published_finding_ids",
        AsyncMock(return_value=set()),
    )

    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()

    gh_client = AsyncMock()
    gh_client.create_pull_request_review = AsyncMock(
        side_effect=AppError("GitHub rate limited", status_code=429, error_code="rate_limited")
    )

    result = await publish_validated_findings(
        db,
        gh_client,
        owner="developer01",
        repo="payment-api",
        pull_number=24,
        commit_sha="abc123sha",
        findings=[f1],
    )

    assert result.published_count == 0
    assert result.failed_count == 1
    saved_comment = db.add.call_args.args[0]
    assert saved_comment.published_status == CommentPublishStatus.FAILED.value
    assert "rate limited" in (saved_comment.error_message or "").lower()


def _patch_worker_db_and_pipeline(
    monkeypatch: pytest.MonkeyPatch,
    *,
    target_sha: str,
    live_github_sha: str,
) -> tuple[SimpleNamespace, AsyncMock]:
    review_id = uuid.uuid4()
    pr_id = uuid.uuid4()
    repo_id = uuid.uuid4()

    review_obj = SimpleNamespace(
        id=review_id,
        pull_request_id=pr_id,
        head_sha=target_sha,
        status=ReviewStatus.QUEUED.value,
        model_name=None,
        started_at=None,
        completed_at=None,
        error_message=None,
    )
    pr_obj = SimpleNamespace(
        id=pr_id,
        repository_id=repo_id,
        github_pr_number=24,
        head_sha=target_sha,
    )
    repo_obj = SimpleNamespace(
        id=repo_id,
        full_name="developer01/payment-api",
    )

    db = AsyncMock()
    db.get = AsyncMock(return_value=review_obj)
    db.scalar = AsyncMock(side_effect=[pr_obj, repo_obj])
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.rollback = AsyncMock()

    session_cm = MagicMock()
    session_cm.__aenter__ = AsyncMock(return_value=db)
    session_cm.__aexit__ = AsyncMock(return_value=None)
    monkeypatch.setattr("app.workers.review_worker.AsyncSessionLocal", lambda: session_cm)
    monkeypatch.setattr(
        "app.workers.review_worker._resolve_repo_github_token",
        AsyncMock(return_value="fake-token"),
    )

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
        repository_full_name="developer01/payment-api",
        head_sha=target_sha,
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
    )

    fake_gh = MagicMock()
    fake_gh.get_pull_request_diff = AsyncMock(return_value=diff_text)
    fake_gh.get_pull_request = AsyncMock(return_value={"head": {"sha": live_github_sha}})
    monkeypatch.setattr("app.workers.review_worker.GitHubClient", lambda **_kw: fake_gh)

    fake_builder = MagicMock()
    fake_builder.build_context = AsyncMock(return_value=ctx)
    monkeypatch.setattr(
        "app.workers.review_worker.RepositoryContextBuilder", lambda _c: fake_builder
    )

    fake_static = MagicMock()
    fake_static.analyze_context = AsyncMock(return_value=[])
    monkeypatch.setattr("app.workers.review_worker.StaticAnalysisEngine", lambda: fake_static)

    fake_ai = MagicMock()
    fake_ai.model_name = "gemini-2.5-flash"
    fake_ai.review_pull_request = AsyncMock(
        return_value=ReviewResultSchema(
            findings=[
                FindingSchema(
                    severity="high",
                    category="bug",
                    title="Possible null reference",
                    file_path="src/a.ts",
                    line_number=2,
                    evidence="return u.name;",
                    description="u may be null",
                    recommendation="Validate u",
                    confidence=0.92,
                )
            ]
        )
    )
    monkeypatch.setattr("app.workers.review_worker.AIReviewService", lambda: fake_ai)

    stored_finding = _make_finding()
    monkeypatch.setattr(
        "app.workers.review_worker._persist_findings",
        AsyncMock(return_value=[stored_finding]),
    )

    publish_mock = AsyncMock()
    monkeypatch.setattr("app.workers.review_worker.publish_validated_findings", publish_mock)

    return review_obj, publish_mock


async def test_worker_skips_publishing_when_pr_head_sha_moved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Memastikan worker TIDAK mengirim komentar jika commit PR sudah berubah."""
    review_obj, publish_mock = _patch_worker_db_and_pipeline(
        monkeypatch,
        target_sha="sha-old-111",
        live_github_sha="sha-new-222",
    )

    result = await process_review_job(
        {},
        repository_id=str(uuid.uuid4()),
        pull_request_id=str(review_obj.pull_request_id),
        review_id=str(review_obj.id),
        head_sha="sha-old-111",
    )

    assert result["status"] == "completed_stale_sha"
    assert review_obj.status == ReviewStatus.COMPLETED.value
    publish_mock.assert_not_awaited()


async def test_worker_completes_full_lifecycle_and_publishes_for_matching_sha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Memastikan worker menjalankan pipeline penuh dan mempublikasikan saat SHA cocok."""
    review_obj, publish_mock = _patch_worker_db_and_pipeline(
        monkeypatch,
        target_sha="sha-match-123",
        live_github_sha="sha-match-123",
    )

    result = await process_review_job(
        {},
        repository_id=str(uuid.uuid4()),
        pull_request_id=str(review_obj.pull_request_id),
        review_id=str(review_obj.id),
        head_sha="sha-match-123",
    )

    assert result["status"] == ReviewStatus.COMPLETED.value
    assert review_obj.status == ReviewStatus.COMPLETED.value
    assert review_obj.model_name == "gemini-2.5-flash"
    publish_mock.assert_awaited_once()
    assert publish_mock.await_args.kwargs["commit_sha"] == "sha-match-123"
