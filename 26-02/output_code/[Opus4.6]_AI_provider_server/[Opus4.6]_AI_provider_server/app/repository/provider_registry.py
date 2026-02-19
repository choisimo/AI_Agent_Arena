from __future__ import annotations

import logging
from typing import Any

from app.config import get_settings
from app.domain.enums import AuthType, ProviderStatus
from app.domain.models import ProviderConfig

logger = logging.getLogger(__name__)


class ProviderRegistry:
    """Manages registered AI providers with topology-aware namespacing.

    Each provider occupies a unique namespace to prevent model ID conflicts.
    Providers are loaded from environment configuration and can be
    dynamically updated at runtime.
    """

    def __init__(self) -> None:
        self._providers: dict[str, ProviderConfig] = {}

    def load_from_settings(self) -> None:
        """Load providers from application settings."""
        settings = get_settings()

        # OpenCode provider (noaicode-serve)
        if settings.opencode.enabled:
            self._providers["opencode"] = ProviderConfig(
                id="opencode",
                name="OpenCode (NoAICode Serve)",
                auth_type=AuthType.NONE,
                status=ProviderStatus.ACTIVE,
                base_url=settings.opencode.base_url,
                priority=10,
                metadata={
                    "timeout": settings.opencode.timeout,
                    "connect_timeout": settings.opencode.connect_timeout,
                },
            )

        # Zen free models provider
        if settings.zen.enabled:
            self._providers["zen"] = ProviderConfig(
                id="zen",
                name="OpenCode Zen (Free Models)",
                auth_type=AuthType.PUBLIC if settings.zen.api_key == "public" else AuthType.API_KEY,
                status=ProviderStatus.ACTIVE,
                base_url=settings.zen.api_base,
                api_key=settings.zen.api_key,
                priority=20,
                metadata={"free_only": settings.zen.free_only},
            )

        # GitHub Copilot provider
        if settings.copilot.enabled:
            auth_type_map = {
                "device_code": AuthType.DEVICE_CODE,
                "web_auth": AuthType.WEB_AUTH,
                "oauth2": AuthType.OAUTH2,
                "api_key": AuthType.API_KEY,
            }
            self._providers["github-copilot"] = ProviderConfig(
                id="github-copilot",
                name="GitHub Copilot",
                auth_type=auth_type_map.get(settings.copilot.auth_type, AuthType.DEVICE_CODE),
                status=ProviderStatus.AUTH_REQUIRED if not settings.copilot.token else ProviderStatus.ACTIVE,
                api_key=settings.copilot.token,
                priority=5,
                metadata={
                    "client_id": settings.copilot.client_id,
                },
            )

        # Generic OpenAI-compatible provider
        if settings.generic_provider.enabled and settings.generic_provider.api_base:
            self._providers[settings.generic_provider.name] = ProviderConfig(
                id=settings.generic_provider.name,
                name=f"Generic ({settings.generic_provider.name})",
                auth_type=AuthType.API_KEY if settings.generic_provider.api_key else AuthType.NONE,
                status=ProviderStatus.ACTIVE,
                base_url=settings.generic_provider.api_base,
                api_key=settings.generic_provider.api_key,
                priority=50,
                metadata={
                    "models": [m.strip() for m in settings.generic_provider.models.split(",") if m.strip()],
                },
            )

        logger.info(
            "Provider registry loaded: %d providers (%s)",
            len(self._providers),
            ", ".join(self._providers.keys()),
        )

    def get(self, provider_id: str) -> ProviderConfig | None:
        return self._providers.get(provider_id)

    def get_all(self) -> dict[str, ProviderConfig]:
        return dict(self._providers)

    def get_active(self) -> list[ProviderConfig]:
        """Get active providers sorted by priority (lower = higher priority)."""
        return sorted(
            [p for p in self._providers.values() if p.is_active],
            key=lambda p: p.priority,
        )

    def register(self, provider: ProviderConfig) -> None:
        if provider.id in self._providers:
            logger.warning("Overwriting existing provider: %s", provider.id)
        self._providers[provider.id] = provider
        logger.info("Provider registered: %s (priority=%d)", provider.id, provider.priority)

    def unregister(self, provider_id: str) -> bool:
        if provider_id in self._providers:
            del self._providers[provider_id]
            logger.info("Provider unregistered: %s", provider_id)
            return True
        return False

    def update_status(self, provider_id: str, status: ProviderStatus) -> bool:
        provider = self._providers.get(provider_id)
        if provider:
            provider.status = status
            logger.info("Provider %s status updated to %s", provider_id, status)
            return True
        return False

    def get_provider_for_model(self, model_id: str) -> ProviderConfig | None:
        """Find the provider that owns a given model (topology-aware lookup)."""
        if "/" in model_id:
            provider_id = model_id.split("/", 1)[0]
            return self._providers.get(provider_id)
        # Search all active providers
        for provider in self.get_active():
            if model_id in provider.models:
                return provider
        return None


_registry_instance: ProviderRegistry | None = None


def get_provider_registry() -> ProviderRegistry:
    global _registry_instance
    if _registry_instance is None:
        _registry_instance = ProviderRegistry()
    return _registry_instance
