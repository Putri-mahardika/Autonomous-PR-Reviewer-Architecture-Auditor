from app.ai.token_manager import ContextBudget, estimate_tokens, truncate_text_by_lines


def test_estimate_tokens_and_budget_tracking() -> None:
    budget = ContextBudget(max_tokens=20)
    assert budget.remaining_tokens == 20
    assert budget.consume("const a = 1;") is True
    assert budget.used_tokens == estimate_tokens("const a = 1;")
    assert budget.consume("x" * 200) is False


def test_truncate_text_by_lines_preserves_whole_lines() -> None:
    sample = "line1\nline2\nline3\nline4\nline5"
    truncated, was_truncated = truncate_text_by_lines(sample, max_tokens=4)

    assert was_truncated is True
    assert truncated.splitlines() == ["line1", "line2"]
