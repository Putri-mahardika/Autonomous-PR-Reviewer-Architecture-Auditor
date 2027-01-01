import hashlib
import hmac

from app.core.exceptions import UnauthorizedError


def compute_github_signature(raw_body: bytes, secret: str) -> str:
    """Menghitung HMAC SHA-256 signature sesuai format header X-Hub-Signature-256 GitHub."""
    digest = hmac.new(
        key=secret.encode("utf-8"),
        msg=raw_body,
        digestmod=hashlib.sha256,
    ).hexdigest()
    return f"sha256={digest}"


def verify_github_signature(
    raw_body: bytes,
    signature_header: str | None,
    secret: str,
) -> None:
    """Memverifikasi keaslian payload webhook GitHub memakai perbandingan constant-time.

    Wajib menggunakan raw request body sebelum di-parse JSON agar hash HMAC cocok.
    """
    if not secret:
        raise UnauthorizedError(
            message="Webhook secret is not configured on the server",
            error_code="webhook_secret_missing",
        )

    if not signature_header or not signature_header.startswith("sha256="):
        raise UnauthorizedError(
            message="Missing or malformed X-Hub-Signature-256 header",
            error_code="invalid_webhook_signature",
        )

    expected_signature = compute_github_signature(raw_body, secret)

    # compare_digest mencegah timing attack saat membandingkan string signature
    if not hmac.compare_digest(expected_signature, signature_header.strip()):
        raise UnauthorizedError(
            message="Invalid webhook signature",
            error_code="invalid_webhook_signature",
        )


def is_supported_pull_request_event(
    event_type: str | None,
    action: str | None,
    supported_actions: list[str],
) -> bool:
    """Memeriksa apakah event termasuk trigger MVP (pull_request: opened / synchronize)."""
    if not event_type or not action:
        return False
    return event_type == "pull_request" and action in supported_actions


def pull_state(pull: dict, action: str = "") -> str:
    if pull.get("merged") or pull.get("merged_at"):
        return "merged"
    if action == "reopened":
        return "open"
    return "closed" if action == "closed" or pull.get("state") == "closed" else "open"
