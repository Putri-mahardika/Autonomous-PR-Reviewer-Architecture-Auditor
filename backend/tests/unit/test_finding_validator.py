from app.ai.schemas import FindingSchema
from app.analyzer.diff_parser import parse_unified_diff
from app.analyzer.finding_validator import FindingValidator
from app.analyzer.repository import (
    ChangedFileContext,
    RepositoryContextPackage,
    add_line_numbers,
)
from app.analyzer.static_analysis import StaticFinding

SAMPLE_CODE = (
    'import { PaymentService } from "./PaymentService";\n'
    "\n"
    "export async function pay(payment: any) {\n"
    "  const total = payment.amount;\n"
    "  return payment.user.id;\n"
    "}\n"
)

SAMPLE_DIFF = (
    "diff --git a/src/PaymentController.ts b/src/PaymentController.ts\n"
    "index 1111111..2222222 100644\n"
    "--- a/src/PaymentController.ts\n"
    "+++ b/src/PaymentController.ts\n"
    "@@ -4,3 +4,3 @@ export async function pay(payment: any) {\n"
    "   const total = payment.amount;\n"
    "-  return payment.id;\n"
    "+  return payment.user.id;\n"
    " }\n"
)


def _build_context(head_sha: str = "sha-abc") -> RepositoryContextPackage:
    parsed = parse_unified_diff(SAMPLE_DIFF)
    file_diff = parsed.supported_files[0]
    return RepositoryContextPackage(
        repository_full_name="dev/payment-api",
        head_sha=head_sha,
        languages=["typescript"],
        parsed_diff=parsed,
        changed_files=[
            ChangedFileContext(
                file_path="src/PaymentController.ts",
                language="typescript",
                diff=file_diff,
                content=SAMPLE_CODE,
                numbered_content=add_line_numbers(SAMPLE_CODE),
            )
        ],
    )


def test_validator_accepts_valid_finding_and_maps_diff_position() -> None:
    validator = FindingValidator()
    ctx = _build_context()
    finding = FindingSchema(
        severity="high",
        category="bug",
        title="Possible null reference",
        file_path="src/PaymentController.ts",
        line_number=5,
        evidence="payment.user.id",
        description="payment.user may be null or undefined.",
        recommendation="Check payment.user before accessing id.",
        confidence=0.92,
    )

    report = validator.validate(
        context=ctx,
        expected_head_sha="sha-abc",
        ai_findings=[finding],
    )

    assert len(report.valid_findings) == 1
    assert len(report.rejected_findings) == 0
    valid = report.valid_findings[0]
    assert valid.validation_status == "valid"
    assert valid.diff_side == "RIGHT"
    assert valid.diff_line == 5
    assert valid.diff_position == 3


def test_validator_rejects_hallucinated_file_line_and_evidence() -> None:
    validator = FindingValidator()
    ctx = _build_context()
    hallucinated = [
        FindingSchema(
            severity="high",
            category="bug",
            title="Wrong file",
            file_path="src/NonExistent.ts",
            line_number=1,
            evidence="payment.user.id",
            description="d",
            recommendation="r",
            confidence=0.9,
        ),
        FindingSchema(
            severity="high",
            category="bug",
            title="Line out of bounds",
            file_path="src/PaymentController.ts",
            line_number=250,
            evidence="payment.user.id",
            description="d",
            recommendation="r",
            confidence=0.9,
        ),
        FindingSchema(
            severity="high",
            category="bug",
            title="Fabricated evidence",
            file_path="src/PaymentController.ts",
            line_number=5,
            evidence="db.executeRawSql(userInput)",
            description="d",
            recommendation="r",
            confidence=0.9,
        ),
        FindingSchema(
            severity="low",
            category="quality",
            title="Low confidence guess",
            file_path="src/PaymentController.ts",
            line_number=5,
            evidence="payment.user.id",
            description="d",
            recommendation="r",
            confidence=0.1,
        ),
    ]

    report = validator.validate(
        context=ctx,
        expected_head_sha="sha-abc",
        ai_findings=hallucinated,
    )
    assert len(report.valid_findings) == 0
    assert len(report.rejected_findings) == 4


def test_validator_marks_off_diff_real_evidence_as_needs_review() -> None:
    validator = FindingValidator()
    ctx = _build_context()
    off_diff = FindingSchema(
        severity="medium",
        category="quality",
        title="Unused variable total",
        file_path="src/PaymentController.ts",
        line_number=4,
        evidence="const total = payment.amount;",
        description="total is never used.",
        recommendation="Remove unused variable.",
        confidence=0.85,
    )

    report = validator.validate(
        context=ctx,
        expected_head_sha="sha-abc",
        ai_findings=[off_diff],
    )
    assert len(report.valid_findings) == 0
    assert len(report.needs_review_findings) == 1
    assert report.needs_review_findings[0].validation_status == "needs_review"


def test_validator_rejects_commit_mismatch_and_deduplicates() -> None:
    validator = FindingValidator()
    ctx = _build_context(head_sha="sha-old")
    finding = FindingSchema(
        severity="high",
        category="bug",
        title="Possible null reference",
        file_path="src/PaymentController.ts",
        line_number=5,
        evidence="payment.user.id",
        description="d",
        recommendation="r",
        confidence=0.9,
    )

    mismatch_report = validator.validate(
        context=ctx,
        expected_head_sha="sha-new",
        ai_findings=[finding],
    )
    assert len(mismatch_report.valid_findings) == 0
    assert len(mismatch_report.rejected_findings) == 1

    # Uji deduplikasi antara static finding & AI finding pada lokasi + kategori sama
    static_f = StaticFinding(
        file_path="src/PaymentController.ts",
        line_number=5,
        severity="high",
        category="bug",
        title="Null check missing",
        description="d",
        evidence="payment.user.id",
        recommendation="r",
        confidence=0.95,
        tool="tsc",
        rule_id="TS2532",
    )
    dedup_report = validator.validate(
        context=ctx,
        expected_head_sha="sha-old",
        ai_findings=[finding],
        static_findings=[static_f],
    )
    assert len(dedup_report.valid_findings) == 1
