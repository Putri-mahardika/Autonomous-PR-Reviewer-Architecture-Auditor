import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from app.analyzer.static_analysis import (
    StaticAnalysisEngine,
    parse_eslint_json,
    parse_semgrep_json,
    parse_tsc_output,
)

INTENTIONALLY_BUGGY_TS = """\
import { exec } from "child_process";

export function runUnsafeQuery(userId: string, expr: string) {
  const query = `SELECT * FROM users WHERE id = ${userId}`;
  const computed = eval(expr);
  exec("ls " + expr);
  return { query, computed };
}
"""


def test_parse_eslint_json_normalizes_findings(tmp_path: Path) -> None:
    target = tmp_path / "src" / "app.js"
    eslint_output = json.dumps(
        [
            {
                "filePath": str(target),
                "messages": [
                    {
                        "ruleId": "no-eval",
                        "severity": 2,
                        "line": 2,
                        "message": "eval can be harmful.",
                    },
                    {
                        "ruleId": "no-var",
                        "severity": 1,
                        "line": 3,
                        "message": "Unexpected var, use let or const instead.",
                    },
                ],
            }
        ]
    )
    contents = {"src/app.js": "const a = 1;\neval('1+1');\nvar b = 2;\n"}
    findings = parse_eslint_json(eslint_output, root_dir=tmp_path, file_contents=contents)

    assert len(findings) == 2
    assert findings[0].tool == "eslint"
    assert findings[0].category == "security"
    assert findings[0].severity == "high"
    assert findings[0].line_number == 2
    assert findings[0].evidence == "eval('1+1');"
    assert findings[1].category == "quality"
    assert findings[1].severity == "low"


def test_parse_tsc_output_normalizes_type_errors(tmp_path: Path) -> None:
    tsc_stdout = (
        f"{tmp_path / 'src' / 'payment.ts'}(5,10): "
        "error TS2339: Property 'user' does not exist on type 'Payment'.\n"
    )
    contents = {"src/payment.ts": "\n\n\n\nreturn payment.user.id;\n"}
    findings = parse_tsc_output(tsc_stdout, root_dir=tmp_path, file_contents=contents)

    assert len(findings) == 1
    assert findings[0].tool == "tsc"
    assert findings[0].rule_id == "TS2339"
    assert findings[0].category == "bug"
    assert findings[0].severity == "high"
    assert findings[0].line_number == 5
    assert findings[0].evidence == "return payment.user.id;"


def test_parse_semgrep_json_normalizes_security_findings(tmp_path: Path) -> None:
    semgrep_stdout = json.dumps(
        {
            "results": [
                {
                    "check_id": "rules.js-ts-sql-template-interpolation",
                    "path": "src/db.ts",
                    "start": {"line": 4},
                    "extra": {
                        "message": "Potential SQL injection via string interpolation.",
                        "severity": "ERROR",
                        "metadata": {"category": "security"},
                        "lines": "const q = `SELECT * FROM users WHERE id = ${id}`;",
                    },
                }
            ]
        }
    )
    findings = parse_semgrep_json(
        semgrep_stdout,
        root_dir=tmp_path,
        file_contents={"src/db.ts": ""},
    )

    assert len(findings) == 1
    assert findings[0].tool == "semgrep"
    assert findings[0].rule_id == "js-ts-sql-template-interpolation"
    assert findings[0].category == "security"
    assert findings[0].severity == "high"
    assert findings[0].line_number == 4


async def test_static_analysis_engine_detects_buggy_code_and_filters_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.analyzer.static_analysis._resolve_binary", lambda *_args: None)
    engine = StaticAnalysisEngine()

    # Hanya baris 4 dan 5 yang masuk diff PR (baris 6 di luar scope changed lines)
    findings = await engine.analyze_files(
        {"src/unsafe.ts": INTENTIONALLY_BUGGY_TS},
        changed_lines_by_file={"src/unsafe.ts": {4, 5}},
        only_changed_lines=True,
    )

    lines_found = {f.line_number for f in findings}
    assert lines_found == {4, 5}
    assert all(f.source == "static_analysis" for f in findings)
    assert any("SQL Injection" in f.title for f in findings)
    assert any("eval()" in f.title for f in findings)


async def test_static_analysis_engine_combines_cli_runners_when_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = StaticAnalysisEngine()
    monkeypatch.setattr(
        engine,
        "_run_eslint",
        AsyncMock(return_value=[]),
    )
    monkeypatch.setattr(
        engine,
        "_run_tsc",
        AsyncMock(
            return_value=parse_tsc_output(
                "src/unsafe.ts(5,18): error TS2304: Cannot find name 'eval2'.",
                root_dir=Path("."),
                file_contents={"src/unsafe.ts": INTENTIONALLY_BUGGY_TS},
            )
        ),
    )
    monkeypatch.setattr(engine, "_run_semgrep", AsyncMock(return_value=[]))

    findings = await engine.analyze_files(
        {"src/unsafe.ts": INTENTIONALLY_BUGGY_TS},
        changed_lines_by_file={"src/unsafe.ts": {4, 5, 6}},
        only_changed_lines=True,
    )

    tools = {f.tool for f in findings}
    assert "tsc" in tools
    assert "builtin" in tools
