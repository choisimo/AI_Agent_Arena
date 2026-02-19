from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base application error with HTTP status code."""

    def __init__(
        self,
        message: str = "Internal server error",
        status_code: int = 500,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.details = details or {}
        self.is_operational = True

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "error": str(self),
            "code": type(self).__name__,
        }
        if self.details:
            result["details"] = self.details
        return result


class ValidationError(AppError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(f"Validation failed for '{field}': {message}", 400, {"field": field})
        self.field = field


class AuthenticationError(AppError):
    _AUTH_PATTERNS = ("401", "403", "token", "auth", "unauthorized", "credential")

    def __init__(self, message: str = "Authentication failed", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, 401, details)

    @classmethod
    def is_auth_error(cls, error: Exception | dict[str, Any]) -> bool:
        if isinstance(error, cls):
            return True
        status = getattr(error, "status_code", None)
        if status in (401, 403):
            return True
        msg = str(error).lower() if isinstance(error, Exception) else str(error.get("message", "")).lower()
        return any(p in msg for p in cls._AUTH_PATTERNS)


class NotFoundError(AppError):
    def __init__(self, resource: str = "Resource", resource_id: str | None = None) -> None:
        msg = f"{resource} not found: {resource_id}" if resource_id else f"{resource} not found"
        super().__init__(msg, 404)
        self.resource = resource
        self.resource_id = resource_id


class UpstreamError(AppError):
    def __init__(self, service: str, message: str, status_code: int = 502) -> None:
        super().__init__(f"{service} error: {message}", status_code)
        self.service = service


class EmptyResponseError(AppError):
    def __init__(self, message: str = "AI provider returned empty response", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, 502, details)


class ProviderExhaustedError(AppError):
    def __init__(self, attempts: list[dict[str, Any]] | None = None) -> None:
        super().__init__("All AI providers failed", 503, {"attempts": attempts or []})
        self.attempts = attempts or []


class RateLimitError(AppError):
    def __init__(self, retry_after: int = 60, details: dict[str, Any] | None = None) -> None:
        super().__init__("Rate limit exceeded. Please slow down.", 429, details)
        self.retry_after = retry_after


class TimeoutError(AppError):
    def __init__(self, operation: str = "Request", timeout_ms: int = 30000) -> None:
        super().__init__(f"{operation} timed out after {timeout_ms}ms", 504)
        self.operation = operation
        self.timeout_ms = timeout_ms


class ConnectionError(AppError):
    _PATTERNS = (
        "econnrefused", "etimedout", "enotfound", "econnreset",
        "socket hang up", "epipe", "ehostunreach", "network error",
        "fetch failed", "connection refused", "connect error",
    )

    def __init__(self, service: str, reason: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(f"Failed to connect to {service}: {reason}", 503, details)
        self.service = service
        self.reason = reason

    @classmethod
    def is_connection_error(cls, error_or_message: str | Exception) -> bool:
        msg = str(error_or_message).lower()
        return any(p in msg for p in cls._PATTERNS)


class ContextLengthError(AppError):
    def __init__(self, current_tokens: int = 0, max_tokens: int = 0, model: str = "unknown") -> None:
        super().__init__(
            f"Context length exceeded: {current_tokens} tokens (max: {max_tokens} for {model})",
            400,
        )
        self.current_tokens = current_tokens
        self.max_tokens = max_tokens
        self.model = model

    @classmethod
    def is_context_length_error(cls, message: str) -> bool:
        msg = message.lower()
        return any(p in msg for p in ("context length", "token limit", "maximum context", "too many tokens"))


class ModelNotFoundError(AppError):
    def __init__(self, model_id: str) -> None:
        super().__init__(f"Model '{model_id}' not found", 404)
        self.model_id = model_id


class ModelDeprecatedError(AppError):
    def __init__(self, model_id: str, replacement: str | None = None) -> None:
        msg = f"Model '{model_id}' is deprecated"
        if replacement:
            msg += f". Use '{replacement}' instead"
        super().__init__(msg, 410)
        self.model_id = model_id
        self.replacement = replacement


class SessionExpiredError(AppError):
    def __init__(self, session_id: str) -> None:
        super().__init__(f"Session '{session_id}' has expired", 410)
        self.session_id = session_id


class SessionBusyError(AppError):
    def __init__(self, session_id: str) -> None:
        super().__init__(f"Session '{session_id}' is busy processing another request", 409)
        self.session_id = session_id
