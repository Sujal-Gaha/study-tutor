from typing import ClassVar


class AppError(Exception):
    """An error with a user-facing message and a stable machine-readable code."""

    status_code: ClassVar[int] = 500
    code: ClassVar[str] = "internal_error"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class AuthError(AppError):
    status_code = 401
    code = "unauthorized"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class InvalidInputError(AppError):
    status_code = 422
    code = "invalid_input"


class LLMOutputError(AppError):
    status_code = 502
    code = "llm_invalid_output"


class LLMUnavailableError(AppError):
    status_code = 503
    code = "llm_unavailable"


class PayloadTooLargeError(AppError):
    status_code = 413
    code = "payload_too_large"
