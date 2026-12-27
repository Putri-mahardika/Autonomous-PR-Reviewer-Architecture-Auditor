from typing import Literal

from pydantic import BaseModel, Field


class FindingSchema(BaseModel):
    """Schema temuan terstruktur dari AI sebelum masuk ke tahap validasi bukti & lokasi."""

    severity: Literal["critical", "high", "medium", "low"]
    category: Literal["bug", "security", "architecture", "quality"]
    title: str = Field(min_length=1, max_length=500)
    file_path: str = Field(min_length=1, max_length=1024)
    line_number: int = Field(ge=1)  # Minimal baris ke-1 (mencegah angka negatif/nol dari LLM)
    evidence: str = Field(min_length=1)
    description: str = Field(min_length=1)
    recommendation: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)  # Estimasi model antara 0 sampai 1


class ReviewResultSchema(BaseModel):
    """Format JSON utama yang wajib dikembalikan oleh LLM provider."""

    findings: list[FindingSchema] = Field(default_factory=list)
