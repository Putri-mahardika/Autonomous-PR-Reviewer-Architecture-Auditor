import asyncio
import json
import logging
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

from app.analyzer.architecture_auditor import audit_architecture_files
from app.analyzer.diff_parser import detect_language
from app.analyzer.repository import RepositoryContextPackage
from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Lokasi file rules Semgrep bawaan proyek
DEFAULT_SEMGREP_RULES_PATH = Path(__file__).resolve().parent / "rules" / "js_ts_rules.yml"
MULTI_LANG_SEMGREP_RULES_PATH = (
    Path(__file__).resolve().parent / "rules" / "multi_lang_rules.yml"
)
# Root workspace & direktori bin lokal untuk auto-detect eslint, tsc, dan semgrep
_WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
_FRONTEND_LOCAL_BIN = _WORKSPACE_ROOT / "frontend" / "node_modules" / ".bin"
_BACKEND_VENV_BIN = _WORKSPACE_ROOT / "backend" / ".venv" / "bin"

# Pola diagnostik TypeScript Compiler: path/file.ts(12,5): error TS2339: ...
_TSC_DIAGNOSTIC_RE = re.compile(
    r"^(?P<path>.+?)\((?P<line>\d+),(?P<col>\d+)\):\s*"
    r"(?P<level>error|warning)\s+(?P<code>TS\d+):\s*(?P<msg>.+)$"
)

# Pola aturan deterministik bawaan (fallback jika CLI eksternal belum terpasang)
_BUILTIN_RULES: tuple[dict[str, object], ...] = (
    {
        "rule_id": "builtin-eval-usage",
        "languages": ("javascript", "typescript", "python"),
        "pattern": r"\beval\s*\(",
        "severity": "high",
        "category": "security",
        "title": "Dangerous eval() usage",
        "description": (
            "Using eval() executes arbitrary strings as code and poses a severe injection risk."
        ),
        "recommendation": "Replace eval() with safe JSON parsing or explicit dispatch logic.",
    },
    {
        "rule_id": "builtin-new-function",
        "languages": ("javascript", "typescript"),
        "pattern": r"\bnew\s+Function\s*\(",
        "severity": "high",
        "category": "security",
        "title": "Dynamic code execution via new Function()",
        "description": (
            "Constructing functions from strings can introduce code injection vulnerabilities."
        ),
        "recommendation": "Avoid dynamic function construction; use static functions instead.",
    },
    {
        "rule_id": "builtin-sql-interpolation",
        "languages": ("javascript", "typescript"),
        "pattern": r"(?:SELECT|INSERT|UPDATE|DELETE)\b[^`\n]*\$\{[^}]+\}",
        "severity": "high",
        "category": "security",
        "title": "Potential SQL Injection via template literal",
        "description": (
            "User-controlled expressions interpolated into SQL strings can allow SQL injection."
        ),
        "recommendation": "Use parameterized queries or prepared statements.",
    },
    {
        "rule_id": "builtin-innerhtml-xss",
        "languages": ("javascript", "typescript"),
        "pattern": r"\.innerHTML\s*=",
        "severity": "medium",
        "category": "security",
        "title": "Potential XSS via innerHTML assignment",
        "description": "Assigning unescaped data to innerHTML can execute injected scripts.",
        "recommendation": "Use textContent or sanitize HTML before rendering.",
    },
    {
        "rule_id": "builtin-react-dangerously-set-innerhtml",
        "languages": ("javascript", "typescript"),
        "pattern": r"dangerouslySetInnerHTML\s*=\s*\{",
        "severity": "medium",
        "category": "security",
        "title": "Potential XSS via dangerouslySetInnerHTML",
        "description": (
            "Rendering unescaped HTML via dangerouslySetInnerHTML can execute injected scripts."
        ),
        "recommendation": "Sanitize HTML (e.g. DOMPurify) or render safe React elements instead.",
    },
    {
        "rule_id": "builtin-child-process-exec",
        "languages": ("javascript", "typescript"),
        "pattern": r"\b(?:child_process\.)?exec(?:Sync)?\s*\(",
        "severity": "high",
        "category": "security",
        "title": "Unsafe shell command execution via exec()",
        "description": "Shell execution with dynamic input can lead to OS command injection.",
        "recommendation": (
            "Use execFile() or spawn() with shell=False and explicit argument arrays."
        ),
    },
    {
        "rule_id": "builtin-python-exec",
        "languages": ("python",),
        "pattern": r"(?<!\.)\bexec\s*\(",
        "severity": "high",
        "category": "security",
        "title": "Dangerous Python exec() usage",
        "description": (
            "Executing dynamic strings with exec() can lead to arbitrary code execution."
        ),
        "recommendation": "Avoid exec() and use explicit function dispatch or structured logic.",
    },
    {
        "rule_id": "builtin-python-subprocess-shell",
        "languages": ("python",),
        "pattern": r"\bsubprocess\.\w+\([^)]*shell\s*=\s*True",
        "severity": "high",
        "category": "security",
        "title": "Unsafe subprocess call with shell=True",
        "description": "Running subprocess with shell=True allows OS command injection.",
        "recommendation": "Pass an argument list and set shell=False.",
    },
    {
        "rule_id": "builtin-python-pickle-loads",
        "languages": ("python",),
        "pattern": r"\bpickle\.loads?\s*\(",
        "severity": "high",
        "category": "security",
        "title": "Unsafe deserialization with pickle",
        "description": "Unpickling untrusted data can execute arbitrary code.",
        "recommendation": "Use JSON or another safe serialization format.",
    },
    {
        "rule_id": "builtin-python-sql-fstring",
        "languages": ("python",),
        "pattern": r"f[\"'](?:SELECT|INSERT|UPDATE|DELETE)\b[^\"']*\{[^}]+\}",
        "severity": "high",
        "category": "security",
        "title": "Potential SQL Injection via Python f-string",
        "description": "Interpolating variables directly into SQL strings risks SQL injection.",
        "recommendation": "Use parameterized SQL queries with bind parameters.",
    },
    {
        "rule_id": "builtin-java-runtime-exec",
        "languages": ("java",),
        "pattern": r"Runtime\.getRuntime\(\)\.exec\s*\(",
        "severity": "high",
        "category": "security",
        "title": "Unsafe command execution via Runtime.exec()",
        "description": (
            "Executing OS commands with concatenated strings can allow command injection."
        ),
        "recommendation": "Use ProcessBuilder with explicit argument lists and input validation.",
    },
    {
        "rule_id": "builtin-java-sql-concat",
        "languages": ("java",),
        "pattern": r"(?:executeQuery|executeUpdate)\s*\([^)]*\+",
        "severity": "high",
        "category": "security",
        "title": "Potential SQL Injection via string concatenation",
        "description": "Concatenating variables into SQL queries in JDBC can allow SQL injection.",
        "recommendation": "Use PreparedStatement with parameterized placeholders (?).",
    },
    {
        "rule_id": "builtin-html-javascript-href",
        "languages": ("html",),
        "pattern": r"href\s*=\s*[\"']javascript:",
        "severity": "high",
        "category": "security",
        "title": "Unsafe javascript: URI in HTML href",
        "description": "Using javascript: in href attributes can trigger XSS vulnerabilities.",
        "recommendation": "Use a valid URL or attach a safe event listener in JS.",
    },
    {
        "rule_id": "builtin-html-target-blank-noopener",
        "languages": ("html",),
        "pattern": (
            r"<a\b[^>]*target\s*=\s*[\"']_blank[\"']"
            r"(?![^>]*rel\s*=\s*[\"'][^\"']*noopener)[^>]*>"
        ),
        "severity": "medium",
        "category": "security",
        "title": "Missing rel=\"noopener noreferrer\" on target=\"_blank\"",
        "description": (
            "External links with target=\"_blank\" without rel=\"noopener\" allow tabnabbing."
        ),
        "recommendation": "Add rel=\"noopener noreferrer\" to the anchor tag.",
    },
)


@dataclass(slots=True)
class StaticFinding:
    """Format finding internal hasil normalisasi dari ESLint, tsc, Semgrep, atau scanner bawaan."""

    file_path: str
    line_number: int
    severity: Literal["critical", "high", "medium", "low"]
    category: Literal["bug", "security", "architecture", "quality"]
    title: str
    description: str
    evidence: str
    recommendation: str
    confidence: float
    tool: str  # "eslint" | "tsc" | "semgrep" | "builtin"
    rule_id: str
    source: str = "static_analysis"


def _resolve_binary(configured_name: str, fallback_local: Path | None = None) -> str | None:
    """Mencari path executable di PATH sistem, venv backend, atau node_modules frontend."""
    found = shutil.which(configured_name)
    if found:
        return found
    if fallback_local and fallback_local.exists():
        return str(fallback_local)
    # Cek otomatis di backend/.venv/bin dan frontend/node_modules/.bin
    for local_dir in (_BACKEND_VENV_BIN, _FRONTEND_LOCAL_BIN):
        candidate = local_dir / Path(configured_name).name
        if candidate.exists():
            return str(candidate)
    return None


async def _run_subprocess(
    cmd: list[str],
    *,
    cwd: Path,
    timeout: int,
    env: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    """Menjalankan tool static analysis secara aman tanpa shell=True dan dengan batas waktu."""
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(cwd),
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout_bytes, stderr_bytes = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        raise
    return (
        proc.returncode or 0,
        stdout_bytes.decode("utf-8", errors="replace"),
        stderr_bytes.decode("utf-8", errors="replace"),
    )


def _extract_line_evidence(file_contents: dict[str, str], file_path: str, line_number: int) -> str:
    """Mengambil baris kode sumber asli sebagai bukti konkret (evidence) temuan."""
    content = file_contents.get(file_path, "")
    lines = content.splitlines()
    if 1 <= line_number <= len(lines):
        snippet = lines[line_number - 1].strip()
        if snippet:
            return snippet[:300]
    return f"Line {line_number} in {file_path}"


def _normalize_relative_path(raw_path: str, root_dir: Path) -> str:
    """Mengubah path absolut/relatif dari output CLI menjadi POSIX path relatif terhadap repo."""
    candidate = Path(raw_path)
    try:
        rel = candidate.resolve().relative_to(root_dir.resolve())
        return rel.as_posix()
    except ValueError:
        return PurePosixPath(raw_path.replace("\\", "/")).as_posix().lstrip("./")


def parse_eslint_json(
    stdout: str,
    *,
    root_dir: Path,
    file_contents: dict[str, str],
) -> list[StaticFinding]:
    """Menormalisasi output JSON ESLint menjadi daftar StaticFinding."""
    if not stdout.strip():
        return []
    try:
        records = json.loads(stdout)
    except json.JSONDecodeError:
        logger.warning("Failed to decode ESLint JSON output")
        return []

    findings: list[StaticFinding] = []
    if not isinstance(records, list):
        return findings

    for file_entry in records:
        raw_path = str(file_entry.get("filePath") or "")
        rel_path = _normalize_relative_path(raw_path, root_dir)
        for msg in file_entry.get("messages") or []:
            rule_id = str(msg.get("ruleId") or "eslint-syntax")
            line_no = max(1, int(msg.get("line") or 1))
            eslint_sev = int(msg.get("severity") or 1)
            text = str(msg.get("message") or "ESLint rule violation")
            is_security = "security" in rule_id or "eval" in rule_id
            findings.append(
                StaticFinding(
                    file_path=rel_path,
                    line_number=line_no,
                    severity="high" if eslint_sev >= 2 and is_security else (
                        "medium" if eslint_sev >= 2 else "low"
                    ),
                    category="security" if is_security else "quality",
                    title=f"ESLint ({rule_id}): {text[:120]}",
                    description=text,
                    evidence=_extract_line_evidence(file_contents, rel_path, line_no),
                    recommendation=f"Resolve ESLint rule '{rule_id}' violation.",
                    confidence=0.95,
                    tool="eslint",
                    rule_id=rule_id,
                )
            )
    return findings


def parse_tsc_output(
    stdout: str,
    *,
    root_dir: Path,
    file_contents: dict[str, str],
) -> list[StaticFinding]:
    """Menormalisasi output diagnostik TypeScript Compiler (tsc --noEmit) menjadi StaticFinding."""
    findings: list[StaticFinding] = []
    for raw_line in stdout.splitlines():
        match = _TSC_DIAGNOSTIC_RE.match(raw_line.strip())
        if not match:
            continue
        rel_path = _normalize_relative_path(match.group("path"), root_dir)
        line_no = max(1, int(match.group("line")))
        code = match.group("code")
        msg = match.group("msg").strip()
        level = match.group("level")
        findings.append(
            StaticFinding(
                file_path=rel_path,
                line_number=line_no,
                severity="high" if level == "error" else "medium",
                category="bug",
                title=f"TypeScript ({code}): {msg[:120]}",
                description=msg,
                evidence=_extract_line_evidence(file_contents, rel_path, line_no),
                recommendation=f"Fix TypeScript type error {code}.",
                confidence=0.98,
                tool="tsc",
                rule_id=code,
            )
        )
    return findings


def parse_semgrep_json(
    stdout: str,
    *,
    root_dir: Path,
    file_contents: dict[str, str],
) -> list[StaticFinding]:
    """Menormalisasi output JSON Semgrep menjadi daftar StaticFinding."""
    if not stdout.strip():
        return []
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError:
        logger.warning("Failed to decode Semgrep JSON output")
        return []

    findings: list[StaticFinding] = []
    for item in data.get("results") or []:
        rel_path = _normalize_relative_path(str(item.get("path") or ""), root_dir)
        start = item.get("start") or {}
        line_no = max(1, int(start.get("line") or 1))
        check_id = str(item.get("check_id") or "semgrep-rule").split(".")[-1]
        extra = item.get("extra") or {}
        message = str(extra.get("message") or "Semgrep rule matched")
        raw_sev = str(extra.get("severity") or "WARNING").upper()
        meta_cat = str((extra.get("metadata") or {}).get("category") or "security").lower()

        sev_map: dict[str, Literal["critical", "high", "medium", "low"]] = {
            "ERROR": "high",
            "WARNING": "medium",
            "INFO": "low",
        }
        cat_val: Literal["bug", "security", "architecture", "quality"] = (
            meta_cat if meta_cat in {"bug", "security", "architecture", "quality"} else "security"  # type: ignore[assignment]
        )

        lines_snippet = str(extra.get("lines") or "").strip()
        evidence = (
            lines_snippet[:300]
            if lines_snippet and lines_snippet != "requires login"
            else _extract_line_evidence(file_contents, rel_path, line_no)
        )
        findings.append(
            StaticFinding(
                file_path=rel_path,
                line_number=line_no,
                severity=sev_map.get(raw_sev, "medium"),
                category=cat_val,
                title=f"Semgrep ({check_id})",
                description=message,
                evidence=evidence,
                recommendation=message,
                confidence=0.92,
                tool="semgrep",
                rule_id=check_id,
            )
        )
    return findings


def scan_with_builtin_rules(file_contents: dict[str, str]) -> list[StaticFinding]:
    """Scanner deterministik bawaan untuk pola bug & keamanan kritis multi-bahasa."""
    findings: list[StaticFinding] = []
    for file_path, content in file_contents.items():
        file_lang = detect_language(file_path)
        for idx, line in enumerate(content.splitlines(), start=1):
            for rule in _BUILTIN_RULES:
                allowed_langs = rule.get("languages")
                if allowed_langs and file_lang not in allowed_langs:  # type: ignore[operator]
                    continue
                if re.search(str(rule["pattern"]), line, flags=re.IGNORECASE):
                    findings.append(
                        StaticFinding(
                            file_path=file_path,
                            line_number=idx,
                            severity=rule["severity"],  # type: ignore[arg-type]
                            category=rule["category"],  # type: ignore[arg-type]
                            title=str(rule["title"]),
                            description=str(rule["description"]),
                            evidence=line.strip()[:300],
                            recommendation=str(rule["recommendation"]),
                            confidence=0.90,
                            tool="builtin",
                            rule_id=str(rule["rule_id"]),
                        )
                    )
    return findings


class StaticAnalysisEngine:
    """Orkestrator Static Analysis (ESLint + tsc + Semgrep + aturan bawaan).

    Seluruh file ditulis ke direktori sementara terisolasi agar repository source code
    tidak pernah dieksekusi dan proses dibatasi sesuai scope file PR.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    def _write_temp_workspace(
        self,
        temp_dir: Path,
        file_contents: dict[str, str],
    ) -> list[Path]:
        """Menulis salinan file JS/TS PR ke folder sementara yang aman."""
        written_paths: list[Path] = []
        for rel_path, content in file_contents.items():
            safe_rel = PurePosixPath(rel_path)
            if safe_rel.is_absolute() or ".." in safe_rel.parts:
                continue
            target = temp_dir / safe_rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            written_paths.append(target)
        return written_paths

    async def _run_eslint(
        self,
        temp_dir: Path,
        targets: list[Path],
        file_contents: dict[str, str],
    ) -> list[StaticFinding]:
        eslint_bin = _resolve_binary(self.settings.ESLINT_BIN)
        js_targets = [
            p
            for p in targets
            if p.suffix.lower() in {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"}
        ]
        if not eslint_bin or not js_targets:
            return []

        # Config terisolasi agar ESLint tidak mengeksekusi plugin milik repo untrusted
        config_path = temp_dir / "eslint.config.mjs"
        config_path.write_text(
            "export default [{ rules: { 'no-eval': 'error', 'no-implied-eval': 'error', "
            "'no-var': 'warn', 'eqeqeq': 'warn', 'no-empty': 'warn' } }];\n",
            encoding="utf-8",
        )
        cmd = [
            eslint_bin,
            "--no-config-lookup",
            "--config",
            str(config_path),
            "--format",
            "json",
            *[str(p) for p in js_targets],
        ]
        try:
            _rc, stdout, _stderr = await _run_subprocess(
                cmd, cwd=temp_dir, timeout=self.settings.STATIC_ANALYSIS_TIMEOUT
            )
            return parse_eslint_json(stdout, root_dir=temp_dir, file_contents=file_contents)
        except Exception as exc:
            logger.warning("ESLint execution skipped/failed: %s", type(exc).__name__)
            return []

    async def _run_tsc(
        self,
        temp_dir: Path,
        targets: list[Path],
        file_contents: dict[str, str],
    ) -> list[StaticFinding]:
        tsc_bin = _resolve_binary(self.settings.TSC_BIN)
        ts_targets = [p for p in targets if p.suffix.lower() in {".ts", ".tsx", ".mts", ".cts"}]
        if not tsc_bin or not ts_targets:
            return []

        cmd = [
            tsc_bin,
            "--noEmit",
            "--pretty",
            "false",
            "--target",
            "ES2022",
            "--module",
            "ESNext",
            "--moduleResolution",
            "bundler",
            "--skipLibCheck",
            *[str(p) for p in ts_targets],
        ]
        try:
            _rc, stdout, _stderr = await _run_subprocess(
                cmd, cwd=temp_dir, timeout=self.settings.STATIC_ANALYSIS_TIMEOUT
            )
            return parse_tsc_output(stdout, root_dir=temp_dir, file_contents=file_contents)
        except Exception as exc:
            logger.warning("TypeScript compiler execution skipped/failed: %s", type(exc).__name__)
            return []

    async def _run_ruff(
        self,
        temp_dir: Path,
        targets: list[Path],
        file_contents: dict[str, str],
    ) -> list[StaticFinding]:
        """Menjalankan Ruff pada file Python PR bila binary ruff tersedia."""
        ruff_bin = _resolve_binary("ruff")
        py_targets = [p for p in targets if p.suffix.lower() in {".py", ".pyi"}]
        if not ruff_bin or not py_targets:
            return []

        cmd = [
            ruff_bin,
            "check",
            "--output-format",
            "json",
            "--no-cache",
            "--select",
            "E,F,B,S",
            *[str(p) for p in py_targets],
        ]
        try:
            _rc, stdout, _stderr = await _run_subprocess(
                cmd, cwd=temp_dir, timeout=self.settings.STATIC_ANALYSIS_TIMEOUT
            )
            if not stdout.strip():
                return []
            records = json.loads(stdout)
            if not isinstance(records, list):
                return []
            findings: list[StaticFinding] = []
            for item in records:
                rel_path = _normalize_relative_path(str(item.get("filename") or ""), temp_dir)
                loc = item.get("location") or {}
                line_no = max(1, int(loc.get("row") or 1))
                code = str(item.get("code") or "ruff")
                msg = str(item.get("message") or "Ruff lint violation")
                is_security = code.startswith("S")
                findings.append(
                    StaticFinding(
                        file_path=rel_path,
                        line_number=line_no,
                        severity="high" if is_security else "low",
                        category="security" if is_security else "quality",
                        title=f"Ruff ({code}): {msg[:120]}",
                        description=msg,
                        evidence=_extract_line_evidence(file_contents, rel_path, line_no),
                        recommendation=f"Resolve Ruff rule '{code}': {msg}",
                        confidence=0.93,
                        tool="ruff",
                        rule_id=code,
                    )
                )
            return findings
        except Exception as exc:
            logger.warning("Ruff execution skipped/failed: %s", type(exc).__name__)
            return []

    async def _run_semgrep(
        self,
        temp_dir: Path,
        targets: list[Path],
        file_contents: dict[str, str],
    ) -> list[StaticFinding]:
        semgrep_bin = _resolve_binary(self.settings.SEMGREP_BIN)
        rule_configs = [
            p for p in (DEFAULT_SEMGREP_RULES_PATH, MULTI_LANG_SEMGREP_RULES_PATH) if p.exists()
        ]
        if not semgrep_bin or not targets or not rule_configs:
            return []

        config_args: list[str] = []
        for cfg in rule_configs:
            config_args.extend(["--config", str(cfg)])

        cmd = [
            semgrep_bin,
            *config_args,
            "--json",
            "--quiet",
            "--no-git-ignore",
            "--metrics=off",
            "--disable-version-check",
            *[str(p) for p in targets],
        ]
        # Isolasi file log/settings Semgrep di temp_dir agar tidak menulis ke $HOME
        import os

        semgrep_env = {
            **os.environ,
            "SEMGREP_SEND_METRICS": "off",
            "SEMGREP_USER_LOG_FILE": str(temp_dir / "semgrep.log"),
            "SEMGREP_SETTINGS_FILE": str(temp_dir / "semgrep_settings.yml"),
        }
        try:
            _rc, stdout, _stderr = await _run_subprocess(
                cmd,
                cwd=temp_dir,
                timeout=self.settings.STATIC_ANALYSIS_TIMEOUT,
                env=semgrep_env,
            )
            return parse_semgrep_json(stdout, root_dir=temp_dir, file_contents=file_contents)
        except Exception as exc:
            logger.warning("Semgrep execution skipped/failed: %s", type(exc).__name__)
            return []

    def _filter_to_pr_scope(
        self,
        findings: list[StaticFinding],
        changed_lines_by_file: dict[str, set[int]],
        *,
        only_changed_lines: bool,
    ) -> list[StaticFinding]:
        """Menyaring temuan agar hanya berasal dari file/baris dalam scope perubahan PR."""
        scoped: list[StaticFinding] = []
        seen_keys: set[tuple[str, int, str]] = set()

        for item in findings:
            if item.file_path not in changed_lines_by_file:
                continue
            changed_lines = changed_lines_by_file[item.file_path]
            if only_changed_lines and changed_lines and item.line_number not in changed_lines:
                continue
            dedup_key = (item.file_path, item.line_number, item.rule_id)
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            scoped.append(item)

        return scoped

    async def analyze_files(
        self,
        file_contents: dict[str, str],
        *,
        changed_lines_by_file: dict[str, set[int]] | None = None,
        only_changed_lines: bool = True,
    ) -> list[StaticFinding]:
        """Menjalankan seluruh static analyzers pada file PR dan menormalisasi hasilnya."""
        if not file_contents:
            return []

        scope_map = changed_lines_by_file or {path: set() for path in file_contents}
        raw_findings: list[StaticFinding] = []

        with tempfile.TemporaryDirectory(prefix="pr_static_") as tmp:
            temp_dir = Path(tmp)
            targets = self._write_temp_workspace(temp_dir, file_contents)
            if targets:
                eslint_res, tsc_res, ruff_res, semgrep_res = await asyncio.gather(
                    self._run_eslint(temp_dir, targets, file_contents),
                    self._run_tsc(temp_dir, targets, file_contents),
                    self._run_ruff(temp_dir, targets, file_contents),
                    self._run_semgrep(temp_dir, targets, file_contents),
                )
                raw_findings.extend(eslint_res)
                raw_findings.extend(tsc_res)
                raw_findings.extend(ruff_res)
                raw_findings.extend(semgrep_res)

        # Tambahkan hasil aturan deterministik bawaan & audit arsitektur
        raw_findings.extend(scan_with_builtin_rules(file_contents))
        for arch in audit_architecture_files(file_contents):
            raw_findings.append(
                StaticFinding(
                    file_path=arch.file_path,
                    line_number=arch.line_number,
                    severity=arch.severity,
                    category="architecture",
                    title=arch.title,
                    description=arch.description,
                    evidence=arch.evidence,
                    recommendation=arch.recommendation,
                    confidence=arch.confidence,
                    tool="architecture",
                    rule_id=arch.rule_id,
                )
            )

        return self._filter_to_pr_scope(
            raw_findings,
            scope_map,
            only_changed_lines=only_changed_lines,
        )

    async def analyze_context(
        self,
        context: RepositoryContextPackage,
        *,
        only_changed_lines: bool = True,
    ) -> list[StaticFinding]:
        """Menjalankan static analysis langsung dari RepositoryContextPackage hasil Phase 3."""
        file_contents: dict[str, str] = {}
        changed_lines_by_file: dict[str, set[int]] = {}

        for changed in context.changed_files:
            if changed.content is not None:
                file_contents[changed.file_path] = changed.content
                changed_lines_by_file[changed.file_path] = changed.diff.changed_line_numbers

        return await self.analyze_files(
            file_contents,
            changed_lines_by_file=changed_lines_by_file,
            only_changed_lines=only_changed_lines,
        )
