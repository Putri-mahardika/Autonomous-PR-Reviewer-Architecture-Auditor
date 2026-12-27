from dataclasses import dataclass, field

from app.ai.schemas import FindingSchema
from app.analyzer.repository import ChangedFileContext, RepositoryContextPackage
from app.analyzer.static_analysis import StaticFinding
from app.models.enums import FindingSource, ValidationStatus


@dataclass(slots=True)
class ValidatedFinding:
    """Hasil akhir finding setelah melewati 7 lapis validasi teknis (Section 6.9)."""

    file_path: str
    line_number: int
    severity: str
    category: str
    title: str
    description: str
    evidence: str
    recommendation: str
    confidence: float
    source: str
    validation_status: str  # "valid" | "needs_review" | "rejected"
    diff_side: str | None = None
    diff_line: int | None = None
    diff_position: int | None = None
    rejection_reason: str | None = None


@dataclass(slots=True)
class ValidationReport:
    """Ringkasan hasil validasi seluruh kandidat temuan untuk satu review."""

    valid_findings: list[ValidatedFinding] = field(default_factory=list)
    needs_review_findings: list[ValidatedFinding] = field(default_factory=list)
    rejected_findings: list[ValidatedFinding] = field(default_factory=list)


def _normalize_whitespace(text: str) -> str:
    return " ".join(text.split())


def _evidence_matches_code(evidence: str, file_content: str, line_number: int) -> bool:
    """Memeriksa apakah bukti kode (`evidence`) benar-benar ada di file sumber."""
    clean_evidence = _normalize_whitespace(evidence)
    if not clean_evidence:
        return False

    lines = file_content.splitlines()
    # Prioritaskan pengecekan di sekitar baris yang dilaporkan (±2 baris)
    start_idx = max(0, line_number - 3)
    end_idx = min(len(lines), line_number + 2)
    window_text = _normalize_whitespace("\n".join(lines[start_idx:end_idx]))
    if clean_evidence in window_text:
        return True

    # Fallback: cek di seluruh isi file jika nomor baris sedikit bergeser
    full_normalized = _normalize_whitespace(file_content)
    return clean_evidence in full_normalized


class FindingValidator:
    """Pipeline 7 lapis untuk menyaring halusinasi LLM sebelum publikasi ke GitHub (Section 6.9).

    Lapisan validasi:
    1. Schema validation
    2. File validation (ada di changed_files PR)
    3. Evidence validation (bukti kode nyata ditemukan di file)
    4. Location & Diff validation (baris valid & pemetaan ke diff_position GitHub)
    5. Commit SHA validation (review terikat commit yang tepat)
    6. Duplicate detection (gabungkan/buang temuan duplikat)
    7. Policy validation (filter confidence terlalu rendah untuk AI)
    """

    def __init__(self, *, min_ai_confidence: float = 0.35) -> None:
        self.min_ai_confidence = min_ai_confidence

    def validate(
        self,
        *,
        context: RepositoryContextPackage,
        expected_head_sha: str,
        ai_findings: list[FindingSchema] | None = None,
        static_findings: list[StaticFinding] | None = None,
    ) -> ValidationReport:
        report = ValidationReport()

        # Lapis 5: Commit Validation — tolak seluruh batch jika SHA konteks tidak cocok
        if context.head_sha != expected_head_sha:
            for item in ai_findings or []:
                report.rejected_findings.append(
                    ValidatedFinding(
                        file_path=item.file_path,
                        line_number=item.line_number,
                        severity=item.severity,
                        category=item.category,
                        title=item.title,
                        description=item.description,
                        evidence=item.evidence,
                        recommendation=item.recommendation,
                        confidence=item.confidence,
                        source=FindingSource.AI.value,
                        validation_status=ValidationStatus.REJECTED.value,
                        rejection_reason="Commit SHA mismatch",
                    )
                )
            return report

        changed_map: dict[str, ChangedFileContext] = {
            cf.file_path: cf for cf in context.changed_files
        }

        # Gabungkan kandidat dari static analysis dan AI
        candidates: list[tuple[str, str, int, str, str, str, str, str, str, float]] = []
        for sf in static_findings or []:
            candidates.append(
                (
                    FindingSource.STATIC_ANALYSIS.value,
                    sf.file_path,
                    sf.line_number,
                    sf.severity,
                    sf.category,
                    sf.title,
                    sf.description,
                    sf.evidence,
                    sf.recommendation,
                    sf.confidence,
                )
            )
        for af in ai_findings or []:
            candidates.append(
                (
                    FindingSource.AI.value,
                    af.file_path,
                    af.line_number,
                    af.severity,
                    af.category,
                    af.title,
                    af.description,
                    af.evidence,
                    af.recommendation,
                    af.confidence,
                )
            )

        seen_keys: set[tuple[str, int, str]] = set()
        seen_titles: set[tuple[str, str]] = set()

        for (
            source,
            file_path,
            line_number,
            severity,
            category,
            title,
            description,
            evidence,
            recommendation,
            confidence,
        ) in candidates:
            # Lapis 1: Schema / sanity check
            if line_number < 1 or not evidence.strip():
                report.rejected_findings.append(
                    ValidatedFinding(
                        file_path=file_path,
                        line_number=max(1, line_number),
                        severity=severity,
                        category=category,
                        title=title,
                        description=description,
                        evidence=evidence,
                        recommendation=recommendation,
                        confidence=confidence,
                        source=source,
                        validation_status=ValidationStatus.REJECTED.value,
                        rejection_reason="Invalid line number or empty evidence",
                    )
                )
                continue

            # Lapis 7: Policy validation untuk confidence AI yang terlalu rendah
            if source == FindingSource.AI.value and confidence < self.min_ai_confidence:
                report.rejected_findings.append(
                    ValidatedFinding(
                        file_path=file_path,
                        line_number=line_number,
                        severity=severity,
                        category=category,
                        title=title,
                        description=description,
                        evidence=evidence,
                        recommendation=recommendation,
                        confidence=confidence,
                        source=source,
                        validation_status=ValidationStatus.REJECTED.value,
                        rejection_reason="Confidence below minimum threshold",
                    )
                )
                continue

            # Lapis 2: File validation — file harus ada dalam perubahan PR
            changed_ctx = changed_map.get(file_path)
            if changed_ctx is None or changed_ctx.content is None:
                report.rejected_findings.append(
                    ValidatedFinding(
                        file_path=file_path,
                        line_number=line_number,
                        severity=severity,
                        category=category,
                        title=title,
                        description=description,
                        evidence=evidence,
                        recommendation=recommendation,
                        confidence=confidence,
                        source=source,
                        validation_status=ValidationStatus.REJECTED.value,
                        rejection_reason="File not present in PR changed files",
                    )
                )
                continue

            total_lines = len(changed_ctx.content.splitlines())
            if line_number > total_lines:
                report.rejected_findings.append(
                    ValidatedFinding(
                        file_path=file_path,
                        line_number=line_number,
                        severity=severity,
                        category=category,
                        title=title,
                        description=description,
                        evidence=evidence,
                        recommendation=recommendation,
                        confidence=confidence,
                        source=source,
                        validation_status=ValidationStatus.REJECTED.value,
                        rejection_reason=f"Line {line_number} exceeds file length ({total_lines})",
                    )
                )
                continue

            # Lapis 3: Evidence validation — bukti harus ditemukan pada file sumber
            if not _evidence_matches_code(evidence, changed_ctx.content, line_number):
                report.rejected_findings.append(
                    ValidatedFinding(
                        file_path=file_path,
                        line_number=line_number,
                        severity=severity,
                        category=category,
                        title=title,
                        description=description,
                        evidence=evidence,
                        recommendation=recommendation,
                        confidence=confidence,
                        source=source,
                        validation_status=ValidationStatus.REJECTED.value,
                        rejection_reason="Evidence snippet not found in source file",
                    )
                )
                continue

            # Lapis 6: Duplicate detection (mencegah temuan ganda antara static & AI)
            loc_key = (file_path, line_number, category)
            title_key = (file_path, title.strip().lower())
            if loc_key in seen_keys or title_key in seen_titles:
                continue
            seen_keys.add(loc_key)
            seen_titles.add(title_key)

            # Lapis 4: Location & Diff mapping validation
            diff_line_map = {
                dl.line_number: dl.diff_position for dl in changed_ctx.diff.added_lines
            }
            if line_number in diff_line_map:
                report.valid_findings.append(
                    ValidatedFinding(
                        file_path=file_path,
                        line_number=line_number,
                        severity=severity,
                        category=category,
                        title=title,
                        description=description,
                        evidence=evidence,
                        recommendation=recommendation,
                        confidence=confidence,
                        source=source,
                        validation_status=ValidationStatus.VALID.value,
                        diff_side="RIGHT",
                        diff_line=line_number,
                        diff_position=diff_line_map[line_number],
                    )
                )
            else:
                # Bukti nyata ada di file, tapi di luar changed lines -> simpan sebagai needs_review
                report.needs_review_findings.append(
                    ValidatedFinding(
                        file_path=file_path,
                        line_number=line_number,
                        severity=severity,
                        category=category,
                        title=title,
                        description=description,
                        evidence=evidence,
                        recommendation=recommendation,
                        confidence=confidence,
                        source=source,
                        validation_status=ValidationStatus.NEEDS_REVIEW.value,
                    )
                )

        return report
