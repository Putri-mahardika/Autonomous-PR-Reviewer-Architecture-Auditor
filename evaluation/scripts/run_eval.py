import argparse
import asyncio
import json
import sys
from pathlib import Path

# Pastikan package backend/app bisa di-import saat script dijalankan dari root
ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))
sys.path.insert(0, str(ROOT_DIR / "evaluation" / "scripts"))

from app.ai.review_service import AIReviewService
from app.analyzer.ast_parser import find_touched_symbols, parse_js_ts_ast
from app.analyzer.diff_parser import parse_unified_diff
from app.analyzer.finding_validator import FindingValidator
from app.analyzer.repository import (
    ChangedFileContext,
    RepositoryContextPackage,
    add_line_numbers,
)
from app.analyzer.static_analysis import StaticAnalysisEngine
from app.core.exceptions import AppError
from metrics import ExpectedIssue, PredictedIssue, compute_metrics, evaluate_case


async def run_evaluation(dataset_path: Path, *, live_llm: bool = False) -> None:
    """Menjalankan evaluasi Precision, Recall, F1, dan FPR terhadap dataset ground truth."""
    cases = json.loads(dataset_path.read_text(encoding="utf-8"))
    static_engine = StaticAnalysisEngine()
    validator = FindingValidator()
    ai_service = AIReviewService() if live_llm else None

    total_tp = total_fp = total_fn = total_tn = 0

    for case in cases:
        file_path = case["file_path"]
        content = case["file_content"]
        parsed_diff = parse_unified_diff(case["diff"])
        file_diff = parsed_diff.supported_files[0]
        ast_summary = parse_js_ts_ast(file_path, content)
        touched = find_touched_symbols(ast_summary, file_diff.changed_line_numbers)

        ctx = RepositoryContextPackage(
            repository_full_name="eval/dataset",
            head_sha="eval-sha-001",
            languages=[file_diff.language or "typescript"],
            parsed_diff=parsed_diff,
            changed_files=[
                ChangedFileContext(
                    file_path=file_path,
                    language=file_diff.language or "typescript",
                    diff=file_diff,
                    content=content,
                    numbered_content=add_line_numbers(content),
                    ast_summary=ast_summary,
                    touched_symbols=touched,
                )
            ],
        )

        static_findings = await static_engine.analyze_context(ctx, only_changed_lines=True)
        ai_findings = []
        if ai_service is not None:
            try:
                ai_result = await ai_service.review_pull_request(
                    ctx, static_findings=static_findings
                )
                ai_findings = ai_result.findings
            except AppError as exc:
                print(f"[{case['case_id']}] LLM skipped due to provider error: {exc.message}")

        report = validator.validate(
            context=ctx,
            expected_head_sha="eval-sha-001",
            ai_findings=ai_findings,
            static_findings=static_findings,
        )

        predicted = [
            PredictedIssue(
                file_path=f.file_path,
                line_number=f.line_number,
                category=f.category,
                severity=f.severity,
            )
            for f in report.valid_findings
        ]
        expected = [ExpectedIssue(**item) for item in case["expected_issues"]]
        tp, fp, fn, tn = evaluate_case(expected, predicted)
        total_tp += tp
        total_fp += fp
        total_fn += fn
        total_tn += tn
        print(f"[{case['case_id']}] TP={tp} FP={fp} FN={fn} TN={tn}")

    metrics = compute_metrics(total_tp, total_fp, total_fn, total_tn)
    print("\n=== Evaluation Summary ===")
    print(f"Dataset : {dataset_path.name} ({len(cases)} cases, live_llm={live_llm})")
    print(f"Precision : {metrics.precision:.4f}")
    print(f"Recall    : {metrics.recall:.4f}")
    print(f"F1 Score  : {metrics.f1_score:.4f}")
    print(f"FPR       : {metrics.false_positive_rate:.4f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run AI & Static Analysis Evaluation")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=ROOT_DIR / "evaluation" / "datasets" / "synthetic" / "js_ts_cases.json",
    )
    parser.add_argument("--live-llm", action="store_true", help="Include live Gemini LLM review")
    args = parser.parse_args()
    asyncio.run(run_evaluation(args.dataset, live_llm=args.live_llm))
