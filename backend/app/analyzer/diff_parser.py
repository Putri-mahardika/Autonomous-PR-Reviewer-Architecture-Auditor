from dataclasses import dataclass, field
from pathlib import PurePosixPath

from unidiff import PatchSet

# Ekstensi file yang didukung untuk review (JS/TS/React.js, Python, Java, HTML)
JS_EXTENSIONS = {".js", ".jsx", ".mjs", ".cjs"}
TS_EXTENSIONS = {".ts", ".tsx", ".mts", ".cts"}
PYTHON_EXTENSIONS = {".py", ".pyi"}
JAVA_EXTENSIONS = {".java"}
HTML_EXTENSIONS = {".html", ".htm"}
SUPPORTED_EXTENSIONS = (
    JS_EXTENSIONS | TS_EXTENSIONS | PYTHON_EXTENSIONS | JAVA_EXTENSIONS | HTML_EXTENSIONS
)


def detect_language(file_path: str) -> str | None:
    """Mendeteksi bahasa pemrograman dari ekstensi file (JS/TS/React, Python, Java, HTML)."""
    suffix = PurePosixPath(file_path).suffix.lower()
    if suffix in TS_EXTENSIONS:
        return "typescript"
    if suffix in JS_EXTENSIONS:
        return "javascript"
    if suffix in PYTHON_EXTENSIONS:
        return "python"
    if suffix in JAVA_EXTENSIONS:
        return "java"
    if suffix in HTML_EXTENSIONS:
        return "html"
    return None


def is_supported_file(file_path: str) -> bool:
    """Memeriksa apakah file termasuk bahasa yang didukung untuk review."""
    return detect_language(file_path) is not None


@dataclass(slots=True)
class DiffLine:
    """Satu baris perubahan di dalam diff beserta nomor baris file & posisi diff."""

    line_number: int
    diff_position: int
    content: str
    line_type: str  # "added" | "removed"


@dataclass(slots=True)
class DiffHunk:
    """Satu blok perubahan (hunk) pada file diff."""

    header: str
    source_start: int
    source_length: int
    target_start: int
    target_length: int
    patch_text: str


@dataclass(slots=True)
class ParsedFileDiff:
    """Hasil parsing terstruktur untuk satu file yang berubah pada Pull Request."""

    file_path: str
    previous_path: str | None
    status: str  # "added" | "modified" | "removed" | "renamed"
    language: str | None
    is_supported: bool
    added_lines: list[DiffLine] = field(default_factory=list)
    removed_lines: list[DiffLine] = field(default_factory=list)
    hunks: list[DiffHunk] = field(default_factory=list)
    raw_patch: str = ""

    @property
    def changed_line_numbers(self) -> set[int]:
        """Himpunan nomor baris baru (sisi RIGHT) yang ditambahkan atau diubah."""
        return {line.line_number for line in self.added_lines}


@dataclass(slots=True)
class ParsedPullRequestDiff:
    """Hasil parsing seluruh diff Pull Request beserta pemisahan file didukung vs dilewati."""

    files: list[ParsedFileDiff] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)

    @property
    def supported_files(self) -> list[ParsedFileDiff]:
        """Daftar file JS/TS yang akan dianalisis lebih lanjut."""
        return [f for f in self.files if f.is_supported and f.status != "removed"]


def parse_unified_diff(raw_diff: str) -> ParsedPullRequestDiff:
    """Mem-parse raw unified diff dari GitHub menjadi struktur file, hunk, dan baris.

    Menghitung `diff_position` (posisi baris di dalam patch file) dan nomor baris
    sisi target (`RIGHT`) agar Finding Validator dapat memvalidasi lokasi inline comment.
    """
    if not raw_diff or not raw_diff.strip():
        return ParsedPullRequestDiff()

    patch_set = PatchSet(raw_diff)
    parsed_files: list[ParsedFileDiff] = []
    skipped_files: list[str] = []

    for patched_file in patch_set:
        file_path = patched_file.path
        previous_path = patched_file.source_file
        if previous_path and previous_path.startswith("a/"):
            previous_path = previous_path[2:]
        if previous_path == "/dev/null":
            previous_path = None

        if patched_file.is_added_file:
            status = "added"
        elif patched_file.is_removed_file:
            status = "removed"
        elif patched_file.is_rename:
            status = "renamed"
        else:
            status = "modified"

        language = detect_language(file_path)
        supported = language is not None

        added_lines: list[DiffLine] = []
        removed_lines: list[DiffLine] = []
        hunks: list[DiffHunk] = []

        # Posisi diff GitHub dihitung 1-based mulai dari baris pertama setelah header hunk pertama
        diff_position = 0
        for hunk in patched_file:
            hunk_header = (
                f"@@ -{hunk.source_start},{hunk.source_length} "
                f"+{hunk.target_start},{hunk.target_length} @@"
            )
            hunk_lines: list[str] = [hunk_header]

            for line in hunk:
                diff_position += 1
                clean_value = line.value.rstrip("\r\n")
                if line.is_added and line.target_line_no is not None:
                    added_lines.append(
                        DiffLine(
                            line_number=line.target_line_no,
                            diff_position=diff_position,
                            content=clean_value,
                            line_type="added",
                        )
                    )
                    hunk_lines.append(f"+{clean_value}")
                elif line.is_removed and line.source_line_no is not None:
                    removed_lines.append(
                        DiffLine(
                            line_number=line.source_line_no,
                            diff_position=diff_position,
                            content=clean_value,
                            line_type="removed",
                        )
                    )
                    hunk_lines.append(f"-{clean_value}")
                else:
                    hunk_lines.append(f" {clean_value}")

            hunks.append(
                DiffHunk(
                    header=hunk_header,
                    source_start=hunk.source_start,
                    source_length=hunk.source_length,
                    target_start=hunk.target_start,
                    target_length=hunk.target_length,
                    patch_text="\n".join(hunk_lines),
                )
            )
            # Setiap header hunk berikutnya ikut dihitung 1 langkah dalam diff position GitHub
            diff_position += 1

        if not supported:
            skipped_files.append(file_path)

        parsed_files.append(
            ParsedFileDiff(
                file_path=file_path,
                previous_path=previous_path,
                status=status,
                language=language,
                is_supported=supported,
                added_lines=added_lines,
                removed_lines=removed_lines,
                hunks=hunks,
                raw_patch=str(patched_file),
            )
        )

    return ParsedPullRequestDiff(files=parsed_files, skipped_files=skipped_files)
