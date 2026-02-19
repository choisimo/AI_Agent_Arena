"""Domain value objects (immutable)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .enums import AuthMethod, ProviderType


@dataclass(frozen=True)
class ModelRef:
    """Identifies a model within a provider."""
    provider_id: str
    model_id: str

    def __str__(self) -> str:
        return f"{self.provider_id}/{self.model_id}"

    @classmethod
    def parse(cls, value: str) -> "ModelRef":
        """Parse 'provider/model' or 'model' string."""
        if "/" in value:
            provider_id, model_id = value.split("/", 1)
            return cls(provider_id=provider_id.strip(), model_id=model_id.strip())
        return cls(provider_id="", model_id=value.strip())


@dataclass(frozen=True)
class RateLimit:
    """Rate limit configuration for an API key."""
    requests_per_minute: int = 60
    tokens_per_minute: int = 100_000
    requests_per_day: int = 10_000


@dataclass(frozen=True)
class ProviderCredential:
    """
    Credential for a specific provider.
    Supports multiple auth methods to avoid topology conflicts.
    """
    provider_type: ProviderType
    auth_method: AuthMethod
    api_key: str | None = None
    bearer_token: str | None = None
    base_url: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def is_configured(self) -> bool:
        """Return True if the credential has the minimum required fields."""
        if self.auth_method == AuthMethod.NO_AUTH:
            return True
        if self.auth_method in (AuthMethod.API_KEY,):
            return bool(self.api_key)
        if self.auth_method in (AuthMethod.BEARER_TOKEN, AuthMethod.DEVICE_CODE):
            return bool(self.bearer_token)
        if self.auth_method == AuthMethod.OAUTH_WEB:
            return bool(self.bearer_token or self.api_key)
        return False


@dataclass(frozen=True)
class TokenUsage:
    """Token usage statistics."""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    @classmethod
    def from_counts(cls, prompt: int, completion: int) -> "TokenUsage":
        return cls(
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=prompt + completion,
        )
