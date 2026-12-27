from app.analyzer.ast_parser import find_touched_symbols, parse_file_ast
from app.analyzer.dependency_analyzer import build_import_candidate_paths
from app.analyzer.static_analysis import scan_with_builtin_rules


def test_python_ast_and_import_resolution() -> None:
    code = (
        "from .utils import helper\n"
        "import app.services.auth\n\n"
        "class UserService:\n"
        "    async def get_user(self, user_id):\n"
        "        return user_id\n"
    )
    summary = parse_file_ast("app/services/user.py", code)
    assert summary.language == "python"
    assert [imp.source for imp in summary.imports] == [".utils", "app.services.auth"]
    assert summary.classes[0].name == "UserService"
    assert summary.functions[0].is_async is True

    touched = find_touched_symbols(summary, {6})
    assert [fn.name for fn in touched] == ["get_user"]

    candidates = build_import_candidate_paths("app/services/user.py", ".utils")
    assert "app/services/utils.py" in candidates


def test_java_ast_and_import_resolution() -> None:
    code = (
        "package com.hospital.service;\n"
        "import com.hospital.repo.PatientRepo;\n"
        "public class AppointmentService {\n"
        "    public String book(String id) {\n"
        "        return id;\n"
        "    }\n"
        "}\n"
    )
    summary = parse_file_ast("src/main/java/com/hospital/service/AppointmentService.java", code)
    assert summary.language == "java"
    assert summary.imports[0].source == "com.hospital.repo.PatientRepo"
    assert summary.classes[0].name == "AppointmentService"
    assert summary.functions[0].name == "book"

    candidates = build_import_candidate_paths(
        "src/main/java/com/hospital/service/AppointmentService.java",
        "com.hospital.repo.PatientRepo",
    )
    assert "src/main/java/com/hospital/repo/PatientRepo.java" in candidates


def test_html_ast_and_asset_resolution() -> None:
    html = (
        "<html><body>\n"
        '<script src="./app.js"></script>\n'
        '<a href="https://example.com" target="_blank">Link</a>\n'
        "</body></html>\n"
    )
    summary = parse_file_ast("public/index.html", html)
    assert summary.language == "html"
    assert summary.imports[0].source == "./app.js"
    assert build_import_candidate_paths("public/index.html", "./app.js") == ["public/app.js"]


def test_builtin_rules_cover_react_python_java_html() -> None:
    findings = scan_with_builtin_rules(
        {
            "src/Card.jsx": (
                "export const Card = ({html}) => "
                "<div dangerouslySetInnerHTML={{__html: html}} />;"
            ),
            "app/run.py": "subprocess.run(cmd, shell=True)",
            "src/Dao.java": 'stmt.executeQuery("SELECT * FROM users WHERE id=" + userId);',
            "index.html": '<a href="javascript:alert(1)">Click</a>',
        }
    )
    rule_ids = {f.rule_id for f in findings}
    assert "builtin-react-dangerously-set-innerhtml" in rule_ids
    assert "builtin-python-subprocess-shell" in rule_ids
    assert "builtin-java-sql-concat" in rule_ids
    assert "builtin-html-javascript-href" in rule_ids
