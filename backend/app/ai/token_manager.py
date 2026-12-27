from dataclasses import dataclass

from app.core.config import get_settings


def estimate_tokens(text: str) -> int:
    """Memperkirakan jumlah token dari teks kode (~4 karakter per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def truncate_text_by_lines(text: str, max_tokens: int) -> tuple[str, bool]:
    """Memotong teks per baris utuh (tidak memotong di tengah baris) agar sesuai batas token."""
    if max_tokens <= 0:
        return "", bool(text)
    if estimate_tokens(text) <= max_tokens:
        return text, False

    kept_lines: list[str] = []
    used_tokens = 0
    for line in text.splitlines():
        line_tokens = estimate_tokens(line + "\n")
        if used_tokens + line_tokens > max_tokens:
            break
        kept_lines.append(line)
        used_tokens += line_tokens

    return "\n".join(kept_lines), True


@dataclass(slots=True)
class ContextBudget:
    """Pengatur anggaran token agar konteks yang dikirim ke LLM tetap fokus dan efisien."""

    max_tokens: int
    used_tokens: int = 0

    @classmethod
    def from_settings(cls) -> "ContextBudget":
        settings = get_settings()
        return cls(max_tokens=settings.MAX_CONTEXT_TOKENS)

    @property
    def remaining_tokens(self) -> int:
        return max(0, self.max_tokens - self.used_tokens)

    def can_fit(self, text: str) -> bool:
        return estimate_tokens(text) <= self.remaining_tokens

    def consume(self, text: str) -> bool:
        """Mencatat pemakaian token jika muat di sisa anggaran; mengembalikan False jika penuh."""
        tokens = estimate_tokens(text)
        if tokens > self.remaining_tokens:
            return False
        self.used_tokens += tokens
        return True
