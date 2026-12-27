from fastapi import Request, status
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Exception dasar aplikasi agar semua error API menghasilkan format JSON seragam."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        error_code: str = "internal_error",
    ) -> None:
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        super().__init__(message)


class BadRequestError(AppError):
    """HTTP 400: request atau parameter tidak valid."""

    def __init__(self, message: str = "Bad request", error_code: str = "bad_request") -> None:
        super().__init__(message, status.HTTP_400_BAD_REQUEST, error_code)


class UnauthorizedError(AppError):
    """HTTP 401: user belum login atau signature/token tidak valid."""

    def __init__(
        self,
        message: str = "Authentication required",
        error_code: str = "unauthorized",
    ) -> None:
        super().__init__(message, status.HTTP_401_UNAUTHORIZED, error_code)


class ForbiddenError(AppError):
    """HTTP 403: user sudah login tetapi tidak punya akses ke resource terkait."""

    def __init__(
        self,
        message: str = "Insufficient permissions",
        error_code: str = "forbidden",
    ) -> None:
        super().__init__(message, status.HTTP_403_FORBIDDEN, error_code)


class NotFoundError(AppError):
    """HTTP 404: repository, PR, review, atau finding tidak ditemukan."""

    def __init__(self, message: str = "Resource not found", error_code: str = "not_found") -> None:
        super().__init__(message, status.HTTP_404_NOT_FOUND, error_code)


class ConflictError(AppError):
    """HTTP 409: konflik state atau duplikasi resource."""

    def __init__(self, message: str = "Resource conflict", error_code: str = "conflict") -> None:
        super().__init__(message, status.HTTP_409_CONFLICT, error_code)


class RateLimitError(AppError):
    """HTTP 429: melebihi batas request / rate limit GitHub atau LLM."""

    def __init__(
        self,
        message: str = "Rate limit exceeded",
        error_code: str = "rate_limited",
    ) -> None:
        super().__init__(message, status.HTTP_429_TOO_MANY_REQUESTS, error_code)


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    """Handler global FastAPI untuk mengubah AppError menjadi JSON response terstruktur."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.error_code,
                "message": exc.message,
            }
        },
    )
