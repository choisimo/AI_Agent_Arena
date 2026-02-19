"""Abstract base provider interface."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator

from ..domain.enums import AuthMethod, FallbackTrigger, ProviderType
from ..domain.exceptions import (
    AuthError,
    ConnectionError,
    ContextLengthError,
    RateLimitError,
    TimeoutError,
)
from ..domain.value_objects import ModelRef, ProviderCredential, TokenUsage


@dataclass
class ProviderResponse:
    """Unified response from any provider."""
    text: str
    model_ref: ModelRef
    usage: TokenUsage = field(default_factory=TokenUsage)
    raw: dict[str, Any] = field(default_factory=dict)
    finish_reason: str = "stop"


class BaseProvider(ABC):
    """
    Abstract base for all AI providers.
    Subclasses implement _chat_completions and declare their topology metadata.
    """

    provider_type: ProviderType
    auth_method: AuthMethod
    default_base_url: str = ""

    def __init__(self, credential: ProviderCredential) -> None:
        self.credential = credential
        self._validate_credential()

    def _validate_credential(self) -> None:
        if not self.credential.is_configured():
            raise ValueError(
                f"Provider '{self.provider_type}' is not configured. "
                f"Required auth method: {self.auth_method}"
            )

    @property
    def provider_id(self) -> str:
        return self.provider_type.value

    @property
    def base_url(self) -> str:
        return self.credential.base_url or self.default_base_url

    def is_available(self) -> bool:
        """Return True if this provider is ready to handle requests."""
        return self.credential.is_configured()

    @abstractmethod
    async def chat_completions(
        self,
        messages: list[dict[str, Any]],
        model: str,
        stream: bool = False,
        **kwargs: Any,
    ) -> ProviderResponse | AsyncGenerator[str, None]:
        """Send chat completion request to the provider."""
        ...

    @abstractmethod
    async def list_models(self) -> list[dict[str, Any]]:
        """Return available models from this provider."""
        ...

    async def close(self) -> None:
        """Release any held resources (HTTP clients, etc.)."""
        pass

    def should_fallback_on(self, exc: Exception) -> bool:
        """
        Determine if this exception should trigger fallback to the next provider.
        Override in subclasses for custom logic.
        """
        return isinstance(exc, (AuthError, RateLimitError, ConnectionError, TimeoutError))

    def classify_error(self, exc: Exception) -> FallbackTrigger | None:
        """Classify an exception into a FallbackTrigger enum value."""
        if isinstance(exc, AuthError):
            return FallbackTrigger.AUTH_ERROR
        if isinstance(exc, RateLimitError):
            return FallbackTrigger.RATE_LIMIT
        if isinstance(exc, ConnectionError):
            return FallbackTrigger.CONNECTION_ERROR
        if isinstance(exc, TimeoutError):
            return FallbackTrigger.TIMEOUT
        if isinstance(exc, ContextLengthError):
            return FallbackTrigger.CONTEXT_LENGTH
        return None

    def _build_headers(self) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.auth_method == AuthMethod.API_KEY and self.credential.api_key:
            headers["Authorization"] = f"Bearer {self.credential.api_key}"
        elif self.auth_method == AuthMethod.BEARER_TOKEN and self.credential.bearer_token:
            headers["Authorization"] = f"Bearer {self.credential.bearer_token}"
        return headers

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(provider={self.provider_id}, url={self.base_url})"
