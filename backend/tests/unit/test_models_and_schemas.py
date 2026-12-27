import uuid

import pytest
from pydantic import ValidationError

import app.models  # noqa: F401
from app.ai.schemas import FindingSchema, ReviewResultSchema
from app.database.base import Base
from app.schemas.finding import FindingStatusUpdateRequest
from app.schemas.repository import RepositoryCreate
from app.schemas.review import ReviewCreateRequest


def test_metadata_contains_all_eight_core_tables() -> None:
    expected_tables = {
        "users",
        "repositories",
        "repository_access",
        "pull_requests",
        "webhook_events",
        "reviews",
        "findings",
        "review_comments",
    }
    assert expected_tables == set(Base.metadata.tables.keys())


def test_key_unique_constraints_and_indexes_exist() -> None:
    pr_constraints = {c.name for c in Base.metadata.tables["pull_requests"].constraints}
    assert "uq_pull_requests_repo_pr_number" in pr_constraints

    access_constraints = {c.name for c in Base.metadata.tables["repository_access"].constraints}
    assert "uq_repository_access_user_repo" in access_constraints

    webhook_indexes = {idx.name for idx in Base.metadata.tables["webhook_events"].indexes}
    assert "ix_webhook_events_delivery_id" in webhook_indexes

    comment_indexes = {idx.name for idx in Base.metadata.tables["review_comments"].indexes}
    assert "uq_review_comments_published_per_finding" in comment_indexes


def test_review_create_request_validation() -> None:
    valid = ReviewCreateRequest(pull_request_id=uuid.uuid4())
    assert isinstance(valid.pull_request_id, uuid.UUID)

    with pytest.raises(ValidationError):
        ReviewCreateRequest(pull_request_id="hello")  # type: ignore[arg-type]


def test_repository_create_validation() -> None:
    repo = RepositoryCreate(full_name="developer01/payment-api")
    assert repo.full_name == "developer01/payment-api"

    with pytest.raises(ValidationError):
        RepositoryCreate(full_name="invalid-repo-name")


def test_finding_schema_validation() -> None:
    valid = FindingSchema(
        severity="high",
        category="bug",
        title="Possible null reference",
        file_path="src/PaymentController.ts",
        line_number=25,
        evidence="payment.user.id",
        description="The user object may be null.",
        recommendation="Validate the user object before accessing id.",
        confidence=0.91,
    )
    result = ReviewResultSchema(findings=[valid])
    assert len(result.findings) == 1

    with pytest.raises(ValidationError):
        FindingSchema(
            severity="urgent",  # type: ignore[arg-type]
            category="bug",
            title="Invalid severity",
            file_path="src/a.ts",
            line_number=1,
            evidence="x",
            description="d",
            recommendation="r",
            confidence=0.5,
        )

    with pytest.raises(ValidationError):
        FindingSchema(
            severity="low",
            category="bug",
            title="Invalid line",
            file_path="src/a.ts",
            line_number=0,
            evidence="x",
            description="d",
            recommendation="r",
            confidence=0.5,
        )

    with pytest.raises(ValidationError):
        FindingSchema(
            severity="low",
            category="bug",
            title="Invalid confidence",
            file_path="src/a.ts",
            line_number=1,
            evidence="x",
            description="d",
            recommendation="r",
            confidence=1.5,
        )


def test_finding_status_update_allows_only_valid_resolution_statuses() -> None:
    req = FindingStatusUpdateRequest(resolution_status="resolved")
    assert req.resolution_status == "resolved"

    with pytest.raises(ValidationError):
        FindingStatusUpdateRequest(resolution_status="deleted")  # type: ignore[arg-type]
