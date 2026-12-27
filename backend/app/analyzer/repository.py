import base64
import logging
from dataclasses import dataclass, field

from app.ai.token_manager import ContextBudget, truncate_text_by_lines
from app.analyzer.ast_parser import (
    FileASTSummary,
    FunctionInfo,
    find_touched_symbols,
    parse_file_ast,
)
from app.analyzer.dependency_analyzer import build_import_candidate_paths
from app.analyzer.diff_parser import ParsedFileDiff, ParsedPullRequestDiff, parse_unified_diff
from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError
from app.github.client import GitHubClient

logger = logging.getLogger(__name__)


def decode_github_file_content(payload: dict) -> str | None:
    """Mendekode isi file base64 dari endpoint GitHub Contents API."""
    content = payload.get("content")
    encoding = payload.get("encoding")
    size = int(payload.get("size") or 0)
    settings = get_settings()

    if not content or size > settings.MAX_FILE_BYTES:
        return None
    if encoding == "base64":
        raw_bytes = base64.b64decode(content)
        return raw_bytes.decode("utf-8", errors="replace")
    if isinstance(content, str):
        return content
    return None


def add_line_numbers(source_code: str, *, start_line: int = 1) -> str:
    """Menambahkan nomor baris pada teks kode agar referensi baris AI tetap akurat."""
    lines = source_code.splitlines()
    return "\n".join(f"{idx}: {line}" for idx, line in enumerate(lines, start=start_line))


@dataclass(slots=True)
class ChangedFileContext:
    """Konteks lengkap untuk satu file yang berubah pada PR."""

    file_path: str
    language: str
    diff: ParsedFileDiff
    content: str | None = None
    numbered_content: str = ""
    ast_summary: FileASTSummary | None = None
    touched_symbols: list[FunctionInfo] = field(default_factory=list)
    truncated: bool = False


@dataclass(slots=True)
class RelatedFileContext:
    """Konteks file terkait yang di-import atau memiliki relasi dependency."""

    file_path: str
    imported_by: str
    content: str
    numbered_content: str
    ast_summary: FileASTSummary | None = None
    truncated: bool = False


@dataclass(slots=True)
class RepositoryContextPackage:
    """Paket konteks terstruktur siap kirim ke Static Analysis & AI Engine (Section 6.3)."""

    repository_full_name: str
    head_sha: str
    languages: list[str]
    parsed_diff: ParsedPullRequestDiff
    changed_files: list[ChangedFileContext] = field(default_factory=list)
    related_files: list[RelatedFileContext] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)
    estimated_tokens: int = 0


class RepositoryContextBuilder:
    """Membangun konteks repository secara bertahap dengan prioritas & batas token.

    Urutan prioritas sesuai Blueprint Section 6.12:
    1. PR diff (wajib)
    2. Changed files + fungsi/class yang tersentuh perubahan
    3. File terkait berdasarkan import / dependency
    4. Repository metadata (bahasa & daftar file)
    """

    def __init__(self, github_client: GitHubClient) -> None:
        self.github_client = github_client
        self.settings = get_settings()

    async def _fetch_file_at_sha(
        self,
        owner: str,
        repo: str,
        file_path: str,
        head_sha: str,
    ) -> str | None:
        """Mengambil isi file dari GitHub terkunci pada commit SHA yang sedang direview."""
        try:
            payload = await self.github_client.get_file_content(
                owner=owner,
                repo=repo,
                path=file_path,
                ref=head_sha,
            )
        except NotFoundError:
            return None
        except AppError as exc:
            logger.warning("Failed to fetch %s@%s: %s", file_path, head_sha[:7], exc.message)
            return None

        if not isinstance(payload, dict):
            return None
        return decode_github_file_content(payload)

    async def _fetch_first_existing_candidate(
        self,
        owner: str,
        repo: str,
        candidates: list[str],
        head_sha: str,
    ) -> tuple[str, str] | None:
        """Mencoba kandidat path import JS/TS hingga menemukan file yang ada di commit SHA."""
        for candidate in candidates[:4]:
            content = await self._fetch_file_at_sha(owner, repo, candidate, head_sha)
            if content is not None:
                return candidate, content
        return None

    async def build_context(
        self,
        *,
        owner: str,
        repo: str,
        head_sha: str,
        raw_diff: str,
        max_context_tokens: int | None = None,
    ) -> RepositoryContextPackage:
        """Merakit RepositoryContextPackage dari diff PR dan file repository di `head_sha`."""
        parsed_diff = parse_unified_diff(raw_diff)
        budget = ContextBudget(
            max_tokens=max_context_tokens or self.settings.MAX_CONTEXT_TOKENS
        )

        # Prioritas 1: Alokasikan anggaran token untuk PR diff terlebih dahulu
        supported_diffs = parsed_diff.supported_files[: self.settings.MAX_DIFF_FILES]
        for file_diff in supported_diffs:
            budget.consume(file_diff.raw_patch)

        changed_contexts: list[ChangedFileContext] = []
        import_requests: list[tuple[str, list[str]]] = []
        languages_found: set[str] = set()

        # Prioritas 2: Ambil isi file yang berubah pada head_sha & ekstrak AST + simbol
        for file_diff in supported_diffs:
            if file_diff.language:
                languages_found.add(file_diff.language)

            content = await self._fetch_file_at_sha(owner, repo, file_diff.file_path, head_sha)
            ast_summary: FileASTSummary | None = None
            touched: list[FunctionInfo] = []
            numbered = ""
            truncated = False

            if content is not None:
                ast_summary = parse_file_ast(
                    file_diff.file_path,
                    content,
                    language=file_diff.language,
                )
                touched = find_touched_symbols(ast_summary, file_diff.changed_line_numbers)

                # Kumpulkan kandidat import untuk tahap pengambilan file terkait
                for imp in ast_summary.imports:
                    candidates = build_import_candidate_paths(file_diff.file_path, imp.source)
                    if candidates:
                        import_requests.append((file_diff.file_path, candidates))

                full_numbered = add_line_numbers(content)
                if budget.consume(full_numbered):
                    numbered = full_numbered
                else:
                    # Sisakan ruang proporsional agar file tetap terbaca tanpa melewati batas
                    slice_budget = min(budget.remaining_tokens, 1500)
                    if slice_budget > 100:
                        numbered, truncated = truncate_text_by_lines(full_numbered, slice_budget)
                        budget.consume(numbered)

            changed_contexts.append(
                ChangedFileContext(
                    file_path=file_diff.file_path,
                    language=file_diff.language or "javascript",
                    diff=file_diff,
                    content=content,
                    numbered_content=numbered,
                    ast_summary=ast_summary,
                    touched_symbols=touched,
                    truncated=truncated,
                )
            )

        # Prioritas 3: Ambil file terkait (direct imports) selama sisa anggaran token mencukupi
        related_contexts: list[RelatedFileContext] = []
        seen_paths: set[str] = {ctx.file_path for ctx in changed_contexts}

        for imported_by, candidates in import_requests:
            if budget.remaining_tokens < 250:
                break
            if any(c in seen_paths for c in candidates):
                continue

            found = await self._fetch_first_existing_candidate(owner, repo, candidates, head_sha)
            if found is None:
                continue

            rel_path, rel_content = found
            if rel_path in seen_paths:
                continue
            seen_paths.add(rel_path)

            rel_ast = parse_file_ast(rel_path, rel_content)
            rel_numbered = add_line_numbers(rel_content)
            truncated = False

            if not budget.consume(rel_numbered):
                slice_budget = min(budget.remaining_tokens, 1200)
                if slice_budget < 120:
                    break
                rel_numbered, truncated = truncate_text_by_lines(rel_numbered, slice_budget)
                budget.consume(rel_numbered)

            related_contexts.append(
                RelatedFileContext(
                    file_path=rel_path,
                    imported_by=imported_by,
                    content=rel_content,
                    numbered_content=rel_numbered,
                    ast_summary=rel_ast,
                    truncated=truncated,
                )
            )

        return RepositoryContextPackage(
            repository_full_name=f"{owner}/{repo}",
            head_sha=head_sha,
            languages=sorted(languages_found),
            parsed_diff=parsed_diff,
            changed_files=changed_contexts,
            related_files=related_contexts,
            skipped_files=parsed_diff.skipped_files,
            estimated_tokens=budget.used_tokens,
        )
