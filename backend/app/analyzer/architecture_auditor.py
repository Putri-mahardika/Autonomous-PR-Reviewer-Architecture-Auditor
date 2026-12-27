import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Literal

from app.analyzer.ast_parser import FileASTSummary, parse_file_ast
from app.analyzer.diff_parser import detect_language

_UI_OR_ROUTE_DIR_TOKENS = (
    "components",
    "pages",
    "views",
    "routes",
    "controllers",
    "api",
)
_DB_IMPORT_TOKENS = (
    "sqlalchemy",
    "asyncpg",
    "psycopg",
    "sqlite3",
    "pymysql",
    "prisma",
    "mongoose",
    "typeorm",
    "sequelize",
    "java.sql",
    "javax.sql",
)
_RAW_SQL_RE = re.compile(
    r"\b(?:SELECT\s+.+?\s+FROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)\b"
)
_PY_BLOCKING_IO_RE = re.compile(r"\b(?:time\.sleep|requests\.(?:get|post|put|delete|patch))\s*\(")

MAX_FUNCTION_LINES = 80
MAX_IMPORTS_PER_FILE = 15


@dataclass(slots=True)
class ArchitectureIssue:
    """Temuan arsitektur deterministik dari analisis struktur file & dependency."""

    file_path: str
    line_number: int
    severity: Literal["critical", "high", "medium", "low"]
    title: str
    description: str
    evidence: str
    recommendation: str
    rule_id: str
    confidence: float = 0.85


def _is_presentation_or_route_layer(file_path: str) -> bool:
    parts = {p.lower() for p in PurePosixPath(file_path).parts[:-1]}
    return bool(parts & set(_UI_OR_ROUTE_DIR_TOKENS))


def _line_at(lines: list[str], line_no: int) -> str:
    if 1 <= line_no <= len(lines):
        return lines[line_no - 1].strip()[:300]
    return ""


def audit_file_architecture(
    file_path: str,
    content: str,
    *,
    ast_summary: FileASTSummary | None = None,
) -> list[ArchitectureIssue]:
    """Menjalankan pemeriksaan arsitektur deterministik pada satu file."""
    issues: list[ArchitectureIssue] = []
    lines = content.splitlines()
    language = detect_language(file_path)
    summary = ast_summary or parse_file_ast(file_path, content, language=language)

    # 1. Pelanggaran batas layer: UI/Route/Controller mengimpor atau mengeksekusi DB langsung
    if _is_presentation_or_route_layer(file_path):
        for imp in summary.imports:
            src_lower = imp.source.lower()
            if any(tok in src_lower for tok in _DB_IMPORT_TOKENS):
                issues.append(
                    ArchitectureIssue(
                        file_path=file_path,
                        line_number=imp.line_number,
                        severity="medium",
                        title=(
                            "Layering violation: direct DB import in presentation/route layer"
                        ),
                        description=(
                            f"File '{file_path}' belongs to a presentation/route layer but "
                            f"imports database dependency '{imp.source}' directly."
                        ),
                        evidence=_line_at(lines, imp.line_number),
                        recommendation=(
                            "Delegate data access to a service or repository layer "
                            "to keep responsibilities decoupled."
                        ),
                        rule_id="arch-layer-violation-import",
                    )
                )

        for idx, line in enumerate(lines, start=1):
            if _RAW_SQL_RE.search(line):
                issues.append(
                    ArchitectureIssue(
                        file_path=file_path,
                        line_number=idx,
                        severity="medium",
                        title="Layering violation: raw SQL in presentation/route layer",
                        description=(
                            f"Raw SQL query found directly inside '{file_path}', mixing "
                            "transport/UI concerns with persistence."
                        ),
                        evidence=line.strip()[:300],
                        recommendation="Move SQL queries into a dedicated repository/DAO module.",
                        rule_id="arch-layer-violation-sql",
                    )
                )

    # 2. Blocking I/O di dalam fungsi async Python
    if language == "python":
        async_ranges = [
            (fn.start_line, fn.end_line, fn.name) for fn in summary.functions if fn.is_async
        ]
        for start, end, fn_name in async_ranges:
            for idx in range(start, min(end, len(lines)) + 1):
                line = lines[idx - 1]
                if _PY_BLOCKING_IO_RE.search(line):
                    issues.append(
                        ArchitectureIssue(
                            file_path=file_path,
                            line_number=idx,
                            severity="high",
                            title=f"Blocking I/O inside async function '{fn_name}'",
                            description=(
                                f"Synchronous blocking call inside async function '{fn_name}' "
                                "can stall the event loop under concurrent load."
                            ),
                            evidence=line.strip()[:300],
                            recommendation=(
                                "Use async equivalents (e.g. asyncio.sleep or httpx.AsyncClient)."
                            ),
                            rule_id="arch-blocking-in-async",
                            confidence=0.92,
                        )
                    )

    # 3. Fungsi terlalu panjang (> MAX_FUNCTION_LINES baris)
    for fn in summary.functions:
        span = fn.end_line - fn.start_line + 1
        if span > MAX_FUNCTION_LINES:
            issues.append(
                ArchitectureIssue(
                    file_path=file_path,
                    line_number=fn.start_line,
                    severity="low",
                    title=f"Oversized function '{fn.name}' ({span} lines)",
                    description=(
                        f"Function '{fn.name}' spans {span} lines, which increases cognitive "
                        "complexity and hinders unit testing."
                    ),
                    evidence=_line_at(lines, fn.start_line),
                    recommendation="Extract cohesive sub-steps into smaller helper functions.",
                    rule_id="arch-oversized-function",
                )
            )

    # 4. Tight coupling: terlalu banyak import dalam satu file
    if len(summary.imports) > MAX_IMPORTS_PER_FILE:
        last_imp_line = summary.imports[-1].line_number
        issues.append(
            ArchitectureIssue(
                file_path=file_path,
                line_number=last_imp_line,
                severity="low",
                title=f"High import coupling ({len(summary.imports)} imports)",
                description=(
                    f"'{file_path}' depends on {len(summary.imports)} modules, suggesting "
                    "multiple responsibilities in one file."
                ),
                evidence=_line_at(lines, last_imp_line),
                recommendation="Split unrelated responsibilities into smaller, focused modules.",
                rule_id="arch-high-import-coupling",
            )
        )

    return issues


def audit_architecture_files(file_contents: dict[str, str]) -> list[ArchitectureIssue]:
    """Menjalankan audit arsitektur pada kumpulan file PR."""
    all_issues: list[ArchitectureIssue] = []
    for file_path, content in file_contents.items():
        all_issues.extend(audit_file_architecture(file_path, content))
    return all_issues
