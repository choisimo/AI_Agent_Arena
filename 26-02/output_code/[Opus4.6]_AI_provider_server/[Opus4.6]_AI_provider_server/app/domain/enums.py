from __future__ import annotations

from enum import StrEnum, unique


@unique
class AuthType(StrEnum):
    API_KEY = "api_key"
    DEVICE_CODE = "device_code"
    WEB_AUTH = "web_auth"
    OAUTH2 = "oauth2"
    PUBLIC = "public"
    NONE = "none"


@unique
class ProviderStatus(StrEnum):
    ACTIVE = "active"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    DISABLED = "disabled"
    AUTH_REQUIRED = "auth_required"


@unique
class ModelStatus(StrEnum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    PREVIEW = "preview"
    UNAVAILABLE = "unavailable"


@unique
class SessionStatus(StrEnum):
    ACTIVE = "active"
    EXPIRED = "expired"
    BUSY = "busy"
    CLOSED = "closed"


@unique
class JobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
