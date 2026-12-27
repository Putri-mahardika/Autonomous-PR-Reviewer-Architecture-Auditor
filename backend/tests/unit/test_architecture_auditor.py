from app.analyzer.architecture_auditor import audit_file_architecture


def test_architecture_auditor_detects_layer_violation_and_blocking_async() -> None:
    code = (
        "import sqlalchemy\n"
        "import time\n\n"
        "async def list_users():\n"
        "    time.sleep(1)\n"
        '    return "SELECT * FROM users"\n'
    )
    issues = audit_file_architecture("app/routes/users.py", code)
    rule_ids = {issue.rule_id for issue in issues}

    assert "arch-layer-violation-import" in rule_ids
    assert "arch-layer-violation-sql" in rule_ids
    assert "arch-blocking-in-async" in rule_ids


def test_architecture_auditor_detects_oversized_function() -> None:
    body = "\n".join(f"    x += {i}" for i in range(85))
    code = f"def huge_fn():\n    x = 0\n{body}\n    return x\n"
    issues = audit_file_architecture("app/services/calc.py", code)
    assert any(issue.rule_id == "arch-oversized-function" for issue in issues)
