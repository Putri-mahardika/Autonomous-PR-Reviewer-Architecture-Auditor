from enum import StrEnum


class AccessRole(StrEnum):
    """Peran akses user terhadap suatu repository pada tabel repository_access."""

    OWNER = "owner"
    COLLABORATOR = "collaborator"


class PullRequestState(StrEnum):
    """Status Pull Request di GitHub."""

    OPEN = "open"
    CLOSED = "closed"
    MERGED = "merged"


class WebhookProcessingStatus(StrEnum):
    """Status pemrosesan event webhook yang masuk dari GitHub."""

    RECEIVED = "received"    # Webhook diterima dan signature valid
    QUEUED = "queued"        # Job analisis sudah dimasukkan ke antrean Redis/ARQ
    PROCESSED = "processed"  # Event selesai ditangani
    IGNORED = "ignored"      # Event/action di luar scope MVP (mis. bukan opened/synchronize)
    FAILED = "failed"        # Gagal diproses


class ReviewStatus(StrEnum):
    """Siklus hidup (lifecycle) satu proses review PR (Blueprint Section 2.6 & 4.6)."""

    RECEIVED = "received"      # Event diterima
    QUEUED = "queued"          # Menunggu giliran di antrean Redis
    ANALYZING = "analyzing"    # Worker mengambil diff + konteks dan menjalankan analisis
    VALIDATING = "validating"  # Memeriksa validitas bukti, baris diff, dan commit SHA
    PUBLISHING = "publishing"  # Mengirim inline comment ke GitHub PR
    COMPLETED = "completed"    # Workflow review selesai
    FAILED = "failed"          # Terjadi error; aman di-retry tanpa duplikasi komentar


class FindingSeverity(StrEnum):
    """Tingkat keparahan temuan masalah."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class FindingCategory(StrEnum):
    """Kategori masalah yang diaudit oleh engine."""

    BUG = "bug"
    SECURITY = "security"
    ARCHITECTURE = "architecture"
    QUALITY = "quality"


class ValidationStatus(StrEnum):
    """Status hasil penyaringan Finding Validator sebelum dipublikasikan ke GitHub."""

    VALID = "valid"                # Bukti, file, dan baris diff terverifikasi
    REJECTED = "rejected"          # Ditolak karena halusinasi / tidak ada bukti valid
    NEEDS_REVIEW = "needs_review"  # Perlu pengecekan manusia di dashboard


class ResolutionStatus(StrEnum):
    """Status tindak lanjut temuan yang dapat diubah developer di dashboard."""

    OPEN = "open"
    RESOLVED = "resolved"
    IGNORED = "ignored"


class FindingSource(StrEnum):
    """Asal deteksi temuan (dari LLM reasoning atau rule-based static analysis)."""

    AI = "ai"
    STATIC_ANALYSIS = "static_analysis"


class CommentPublishStatus(StrEnum):
    """Status publikasi komentar inline ke GitHub PR (terpisah dari status Review)."""

    PENDING = "pending"
    PUBLISHED = "published"
    FAILED = "failed"
