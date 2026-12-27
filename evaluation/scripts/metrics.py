from dataclasses import dataclass


@dataclass(slots=True)
class ExpectedIssue:
    """Label ground truth untuk satu masalah nyata pada dataset evaluasi."""

    file_path: str
    line_number: int
    category: str
    severity: str


@dataclass(slots=True)
class PredictedIssue:
    """Temuan yang dihasilkan oleh sistem (AI / static analysis) pada kasus uji."""

    file_path: str
    line_number: int
    category: str
    severity: str


@dataclass(slots=True)
class EvaluationMetrics:
    """Hasil pengukuran Confusion Matrix, Precision, Recall, F1, dan FPR (Section 8.7–8.8)."""

    true_positives: int
    false_positives: int
    false_negatives: int
    true_negatives: int
    precision: float
    recall: float
    f1_score: float
    false_positive_rate: float


def compute_metrics(
    tp: int,
    fp: int,
    fn: int,
    tn: int,
) -> EvaluationMetrics:
    """Menghitung Precision, Recall, F1-score, dan False Positive Rate."""
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1_score = (
        (2 * precision * recall) / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    return EvaluationMetrics(
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        true_negatives=tn,
        precision=round(precision, 4),
        recall=round(recall, 4),
        f1_score=round(f1_score, 4),
        false_positive_rate=round(fpr, 4),
    )


def evaluate_case(
    expected: list[ExpectedIssue],
    predicted: list[PredictedIssue],
    *,
    line_tolerance: int = 2,
) -> tuple[int, int, int, int]:
    """Membandingkan hasil prediksi sistem terhadap ground truth untuk satu PR uji."""
    if not expected:
        if not predicted:
            return (0, 0, 0, 1)  # True Negative: kode bersih dan tidak ada laporan palsu
        return (0, len(predicted), 0, 0)

    matched_expected: set[int] = set()
    tp = 0
    fp = 0

    for pred in predicted:
        match_idx: int | None = None
        for idx, exp in enumerate(expected):
            if idx in matched_expected:
                continue
            same_file = pred.file_path == exp.file_path
            same_cat = pred.category == exp.category
            close_line = abs(pred.line_number - exp.line_number) <= line_tolerance
            if same_file and same_cat and close_line:
                match_idx = idx
                break

        if match_idx is not None:
            matched_expected.add(match_idx)
            tp += 1
        else:
            fp += 1

    fn = len(expected) - len(matched_expected)
    return (tp, fp, fn, 0)
