from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from typing import Any


class BaseProviderAdapter(ABC):
    """Abstract base class for all AI provider adapters.

    Each adapter encapsulates the communication protocol for a specific
    provider, ensuring topology isolation between providers.
    """

    @property
    @abstractmethod
    def provider_id(self) -> str:
        ...

    @abstractmethod
    async def chat_completion(
        self,
        model: str,
        messages: list[dict[str, Any]],
        stream: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any] | AsyncGenerator[str, None]:
        ...

    @abstractmethod
    async def list_models(self) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    async def health_check(self) -> dict[str, Any]:
        ...

    @abstractmethod
    async def close(self) -> None:
        ...

    def can_retry_error(self, error: Exception) -> bool:
        """Override in subclasses for provider-specific retry logic."""
        return False
