"""Base provider interface for plugin system."""

from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4

from app.domain.base import AuthType
from app.domain.provider import Provider, ProviderConfig, ProviderModel


@dataclass
class ChatRequest:
    """Chat completion request."""

    model: str
    messages: list[dict[str, Any]]
    temperature: float | None = None
    max_tokens: int | None = None
    top_p: float | None = None
    stop: str | list[str] | None = None
    stream: bool = False
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | dict[str, Any] | None = None
    user: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ChatResponse:
    """Chat completion response."""

    id: str = field(default_factory=lambda: f"chatcmpl-{uuid4().hex[:8]}")
    model: str = ""
    provider: str = ""
    content: str = ""
    finish_reason: str = "stop"
    usage: dict[str, int] = field(default_factory=lambda: {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
    created: int = field(default_factory=lambda: int(datetime.utcnow().timestamp()))
    tool_calls: list[dict[str, Any]] | None = None
    raw_response: dict[str, Any] = field(default_factory=dict)


@dataclass
class StreamChunk:
    """Streaming response chunk."""

    id: str
    model: str
    provider: str
    delta: str
    finish_reason: str | None = None
    created: int = field(default_factory=lambda: int(datetime.utcnow().timestamp()))


class BaseProvider(ABC):
    """Abstract base provider interface."""

    provider_id: str = ""
    provider_name: str = ""
    auth_type: AuthType = AuthType.NONE

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self._client: Any = None

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the provider client."""
        ...

    @abstractmethod
    async def close(self) -> None:
        """Close the provider client."""
        ...

    @abstractmethod
    async def chat(self, request: ChatRequest) -> ChatResponse:
        """Send a chat completion request."""
        ...

    @abstractmethod
    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[StreamChunk, None]:
        """Send a streaming chat completion request."""
        ...

    @abstractmethod
    async def get_models(self) -> list[ProviderModel]:
        """Get available models from this provider."""
        ...

    @abstractmethod
    async def validate_auth(self) -> bool:
        """Validate authentication credentials."""
        ...

    async def get_provider_info(self) -> Provider:
        """Get provider entity with models."""
        models = await self.get_models()
        return Provider(
            id=self.provider_id,
            name=self.provider_name,
            display_name=self.provider_name,
            config=self.config,
            models={m.id: m for m in models},
        )

    def _build_headers(self) -> dict[str, str]:
        """Build HTTP headers for requests."""
        return self.config.get_auth_headers()

    def _parse_model_id(self, model: str) -> str:
        """Parse model ID from provider/model format."""
        if "/" in model:
            return model.split("/", 1)[1]
        return model


class ProviderError(Exception):
    """Base provider error."""

    def __init__(self, provider: str, message: str, status_code: int = 500) -> None:
        self.provider = provider
        self.status_code = status_code
        super().__init__(f"[{provider}] {message}")


class AuthError(ProviderError):
    """Authentication error."""

    def __init__(self, provider: str, message: str = "Authentication failed") -> None:
        super().__init__(provider, message, 401)


class RateLimitError(ProviderError):
    """Rate limit error."""

    def __init__(self, provider: str, retry_after: int = 60) -> None:
        self.retry_after = retry_after
        super().__init__(provider, f"Rate limit exceeded. Retry after {retry_after}s", 429)


class ModelNotFoundError(ProviderError):
    """Model not found error."""

    def __init__(self, provider: str, model: str) -> None:
        super().__init__(provider, f"Model '{model}' not found", 404)


class ContextLengthError(ProviderError):
    """Context length exceeded error."""

    def __init__(self, provider: str, requested: int, limit: int) -> None:
        self.requested = requested
        self.limit = limit
        super().__init__(provider, f"Context length {requested} exceeds limit {limit}", 400)
