"""Domain exception hierarchy."""
from __future__ import annotations


class AppError(Exception):
    """Base application error with HTTP status code."""

    def __init__(self, message: str, status_code: int = 500, details: object = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details
        self.is_operational = True


class AuthError(AppError):
    def __init__(self, message: str = "Authentication failed", details: object = None) -> None:
        super().__init__(message, 401, details)

    @staticmethod
    def is_auth_error(error: Exception | dict) -> bool:
        if isinstance(error, AuthError):
            return True
        status = getattr(error, "status_code", None)
        if status in (401, 403):
            return True
        msg = str(getattr(error, "message", error)).lower()
        return any(k in msg for k in ("401", "403", "token", "auth", "unauthorized", "credential"))


class NotFoundError(AppError):
    def __init__(self, resource: str = "Resource", resource_id: object = None) -> None:
        msg = f"{resource} not found: {resource_id}" if resource_id else f"{resource} not found"
        super().__init__(msg, 404)
        self.resource = resource
        self.resource_id = resource_id


class ValidationError(AppError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(f"Validation failed for '{field}': {message}", 400, {"field": field})
        self.field = field


class UpstreamError(AppError):
    def __init__(self, service: str, message: str, original_status: int = 502) -> None:
        super().__init__(f"{service} error: {message}", original_status)
        self.service = service


class EmptyResponseError(AppError):
    def __init__(self, message: str = "AI provider returned empty response", details: object = None) -> None:
        super().__init__(message, 502, details)


class AllProvidersFailedError(AppError):
    def __init__(self, attempts: list = None) -> None:
        super().__init__("All AI providers failed", 503, {"attempts": attempts or []})
        self.attempts = attempts or []


class RateLimitError(AppError):
    def __init__(self, retry_after: int = 60, details: object = None) -> None:
        super().__init__("Rate limit exceeded. Please slow down.", 429, details)
        self.retry_after = retry_after


class TimeoutError(AppError):
    def __init__(self, operation: str = "Request", timeout_ms: int = 30_000) -> None:
        super().__init__(f"{operation} timed out after {timeout_ms}ms", 504)
        self.operation = operation
        self.timeout_ms = timeout_ms


class ConnectionError(AppError):
    _PATTERNS = [
        "econnrefused", "etimedout", "enotfound", "econnreset",
        "socket hang up", "epipe", "ehostunreach", "network error",
        "fetch failed", "connection refused", "connect error",
    ]

    def __init__(self, service: str, reason: str, details: object = None) -> None:
        super().__init__(f"Failed to connect to {service}: {reason}", 503, details)
        self.service = service
        self.reason = reason

    @classmethod
    def from_exception(cls, exc: Exception, service: str = "upstream") -> "ConnectionError":
        reason = cls._detect_reason(exc)
        return cls(service, reason, {"original": str(exc)})

    @staticmethod
    def _detect_reason(exc: Exception) -> str:
        msg = str(exc).lower()
        if "econnrefused" in msg or "connection refused" in msg:
            return "Service unavailable"
        if "etimedout" in msg or "timed out" in msg:
            return "Connection timeout"
        if "enotfound" in msg:
            return "DNS resolution failed"
        if "econnreset" in msg:
            return "Connection reset by peer"
        return "Unknown connection error"

    @classmethod
    def is_connection_error(cls, exc: Exception) -> bool:
        msg = str(exc).lower()
        return any(p in msg for p in cls._PATTERNS)


class ContextLengthError(AppError):
    def __init__(self, current_tokens: int, max_tokens: int, model: str = "unknown") -> None:
        super().__init__(
            f"Context length exceeded: {current_tokens} tokens (max: {max_tokens} for {model})",
            400,
        )
        self.current_tokens = current_tokens
        self.max_tokens = max_tokens
        self.model = model

    @staticmethod
    def is_context_length_error(message: str) -> bool:
        msg = message.lower()
        return any(k in msg for k in ("context length", "token limit", "maximum context", "too many tokens"))


class ModelNotFoundError(AppError):
    def __init__(self, model_id: str) -> None:
        super().__init__(f"Model '{model_id}' not found", 404)
        self.model_id = model_id


class ModelDeprecatedError(AppError):
    def __init__(self, model_id: str, replacement: str | None = None) -> None:
        msg = f"Model '{model_id}' is deprecated"
        if replacement:
            msg += f". Use '{replacement}' instead."
        super().__init__(msg, 410)
        self.model_id = model_id
        self.replacement = replacement


class ProviderConflictError(AppError):
    """Raised when provider topology has a conflict (e.g. same port, duplicate ID)."""

    def __init__(self, provider_id: str, reason: str) -> None:
        super().__init__(f"Provider topology conflict for '{provider_id}': {reason}", 500)
        self.provider_id = provider_id
