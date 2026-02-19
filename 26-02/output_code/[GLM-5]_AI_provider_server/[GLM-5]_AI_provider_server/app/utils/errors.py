"""Custom error classes for the application."""

from typing import Any


class AppError(Exception):
    """Base application error."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for API responses."""
        return {
            "error": self.__class__.__name__,
            "message": self.message,
            "details": self.details,
        }


class ValidationError(AppError):
    """Validation error."""

    pass


class NotFoundError(AppError):
    """Resource not found error."""

    pass


class AuthenticationError(AppError):
    """Authentication error."""

    pass


class AuthorizationError(AppError):
    """Authorization error."""

    pass


class RateLimitExceededError(AppError):
    """Rate limit exceeded error."""

    def __init__(self, retry_after: int = 60) -> None:
        self.retry_after = retry_after
        super().__init__(f"Rate limit exceeded. Retry after {retry_after} seconds.")


class ProviderUnavailableError(AppError):
    """Provider unavailable error."""

    pass


class ModelNotAvailableError(AppError):
    """Model not available error."""

    def __init__(self, model_id: str, reason: str = "") -> None:
        self.model_id = model_id
        message = f"Model '{model_id}' is not available"
        if reason:
            message += f": {reason}"
        super().__init__(message)


class ContextLengthExceededError(AppError):
    """Context length exceeded error."""

    def __init__(self, requested: int, limit: int) -> None:
        self.requested = requested
        self.limit = limit
        super().__init__(f"Context length {requested} exceeds limit {limit}")


class EmptyResponseError(AppError):
    """Empty response from provider error."""

    pass


class AllProvidersFailedError(AppError):
    """All providers failed error."""

    def __init__(self, attempts: list[dict[str, Any]]) -> None:
        self.attempts = attempts
        super().__init__("All providers failed to respond")

    def to_dict(self) -> dict[str, Any]:
        return {
            **super().to_dict(),
            "attempts": self.attempts,
        }
