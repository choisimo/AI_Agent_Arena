"""Base domain entities and value objects."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any
from uuid import uuid4


class ProviderStatus(str, Enum):
    """Provider availability status."""

    ACTIVE = "active"
    DEPRECATED = "deprecated"
    MAINTENANCE = "maintenance"
    OFFLINE = "offline"


class ModelStatus(str, Enum):
    """Model availability status."""

    ACTIVE = "active"
    DEPRECATED = "deprecated"
    SUNSET = "sunset"
    BETA = "beta"


class AuthType(str, Enum):
    """Authentication types for providers."""

    NONE = "none"
    API_KEY = "api_key"
    DEVICE_CODE = "device_code"
    WEB_AUTH = "web_auth"
    OAUTH2 = "oauth2"


class ModalityType(str, Enum):
    """Input/output modalities."""

    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"


@dataclass(frozen=True)
class EntityId:
    """Base entity identifier value object."""

    value: str = field(default_factory=lambda: str(uuid4()))

    def __str__(self) -> str:
        return self.value

    def __eq__(self, other: object) -> bool:
        if isinstance(other, EntityId):
            return self.value == other.value
        if isinstance(other, str):
            return self.value == other
        return False


@dataclass
class TimestampMixin:
    """Mixin for timestamp tracking."""

    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)

    def touch(self) -> None:
        """Update the updated_at timestamp."""
        self.updated_at = datetime.utcnow()


@dataclass
class AuditableMixin:
    """Mixin for audit logging."""

    created_by: str | None = None
    updated_by: str | None = None
    version: int = 1


@dataclass(frozen=True)
class Cost:
    """Cost information for a model."""

    input_per_token: float = 0.0
    output_per_token: float = 0.0
    currency: str = "USD"

    @property
    def is_free(self) -> bool:
        """Check if the model is free to use."""
        return self.input_per_token == 0.0 and self.output_per_token == 0.0

    def calculate(self, input_tokens: int, output_tokens: int) -> float:
        """Calculate total cost for given token counts."""
        return (self.input_per_token * input_tokens) + (self.output_per_token * output_tokens)


@dataclass(frozen=True)
class ContextWindow:
    """Context window limits for a model."""

    max_input_tokens: int = 8192
    max_output_tokens: int = 4096

    @property
    def total(self) -> int:
        """Total context window size."""
        return self.max_input_tokens + self.max_output_tokens


@dataclass(frozen=True)
class Capabilities:
    """Model capabilities."""

    supports_text: bool = True
    supports_vision: bool = False
    supports_audio: bool = False
    supports_video: bool = False
    supports_tool_call: bool = False
    supports_streaming: bool = True
    supports_reasoning: bool = False
    supports_function_calling: bool = False

    def has_capability(self, capability: str) -> bool:
        """Check if a specific capability is supported."""
        capability_map = {
            "text": self.supports_text,
            "vision": self.supports_vision,
            "audio": self.supports_audio,
            "video": self.supports_video,
            "tool_call": self.supports_tool_call,
            "streaming": self.supports_streaming,
            "reasoning": self.supports_reasoning,
            "function_calling": self.supports_function_calling,
        }
        return capability_map.get(capability, False)


@dataclass(frozen=True)
class RateLimit:
    """Rate limit configuration."""

    requests_per_minute: int = 60
    tokens_per_minute: int = 100000
    requests_per_day: int | None = None

    def to_headers(self) -> dict[str, str]:
        """Convert to HTTP headers format."""
        headers = {
            "X-RateLimit-Limit-RPM": str(self.requests_per_minute),
            "X-RateLimit-Limit-TPM": str(self.tokens_per_minute),
        }
        if self.requests_per_day:
            headers["X-RateLimit-Limit-RPD"] = str(self.requests_per_day)
        return headers


@dataclass
class Metadata:
    """Flexible metadata container."""

    data: dict[str, Any] = field(default_factory=dict)

    def get(self, key: str, default: Any = None) -> Any:
        """Get a metadata value."""
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a metadata value."""
        self.data[key] = value

    def remove(self, key: str) -> None:
        """Remove a metadata value."""
        self.data.pop(key, None)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return self.data.copy()
