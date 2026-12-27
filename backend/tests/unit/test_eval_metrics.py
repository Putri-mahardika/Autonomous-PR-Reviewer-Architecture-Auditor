import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "evaluation" / "scripts"))

from metrics import ExpectedIssue, PredictedIssue, compute_metrics, evaluate_case  # noqa: E402


def test_compute_metrics_precision_recall_f1_and_fpr() -> None:
    metrics = compute_metrics(tp=80, fp=20, fn=20, tn=180)
    assert metrics.precision == 0.8
    assert metrics.recall == 0.8
    assert metrics.f1_score == 0.8
    assert metrics.false_positive_rate == 0.1


def test_evaluate_case_handles_line_tolerance_and_true_negative() -> None:
    expected = [ExpectedIssue("src/a.ts", 10, "security", "high")]
    predicted = [PredictedIssue("src/a.ts", 11, "security", "high")]
    assert evaluate_case(expected, predicted, line_tolerance=2) == (1, 0, 0, 0)
    assert evaluate_case([], []) == (0, 0, 0, 1)
