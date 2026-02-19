"""Provider registry for dynamic provider loading."""

import importlib
import pkgutil
from pathlib import Path
from typing import Any, Type

from app.config.settings import get_settings
from app.domain.base import AuthType
from app.domain.provider import ProviderConfig
from app.providers.base import BaseProvider, ProviderError


class ProviderRegistry:
    """Registry for managing provider instances."""

    _instance: "ProviderRegistry | None" = None

    def __init__(self) -> None:
        self._providers: dict[str, BaseProvider] = {}
        self._provider_classes: dict[str, Type[BaseProvider]] = {}
        self._discovered = False

    @classmethod
    def get_instance(cls) -> "ProviderRegistry":
        """Get singleton instance."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def register_class(self, provider_class: Type[BaseProvider]) -> None:
        """Register a provider class."""
        self._provider_classes[provider_class.provider_id] = provider_class

    def register_instance(self, provider: BaseProvider) -> None:
        """Register a provider instance."""
        self._providers[provider.provider_id] = provider

    async def get_provider(self, provider_id: str) -> BaseProvider:
        """Get or create a provider instance."""
        # Check if instance exists
        if provider_id in self._providers:
            return self._providers[provider_id]

        # Create from registered class
        if provider_id in self._provider_classes:
            provider_class = self._provider_classes[provider_id]
            config = self._get_config(provider_id)
            provider = provider_class(config)
            await provider.initialize()
            self._providers[provider_id] = provider
            return provider

        raise ProviderError(provider_id, f"Provider '{provider_id}' not registered")

    async def get_all_providers(self) -> dict[str, BaseProvider]:
        """Get all registered provider instances."""
        for provider_id in self._provider_classes:
            if provider_id not in self._providers:
                try:
                    await self.get_provider(provider_id)
                except Exception:
                    continue
        return self._providers.copy()

    def discover_providers(self) -> None:
        """Auto-discover providers from the providers package."""
        if self._discovered:
            return

        providers_path = Path(__file__).parent

        for _, module_name, _ in pkgutil.iter_modules([str(providers_path)]):
            if module_name in ("base", "registry", "__init__"):
                continue

            try:
                module = importlib.import_module(f"app.providers.{module_name}")
                for attr_name in dir(module):
                    attr = getattr(module, attr_name)
                    if (
                        isinstance(attr, type)
                        and issubclass(attr, BaseProvider)
                        and attr is not BaseProvider
                        and hasattr(attr, "provider_id")
                    ):
                        self.register_class(attr)
            except Exception as e:
                print(f"Failed to load provider module {module_name}: {e}")

        self._discovered = True

    def _get_config(self, provider_id: str) -> ProviderConfig:
        """Get configuration for a provider from settings."""
        settings = get_settings()

        config_map: dict[str, dict[str, Any]] = {
            "openai": {
                "base_url": settings.provider.openai_base_url,
                "api_key": settings.provider.openai_api_key,
                "auth_type": AuthType.API_KEY,
            },
            "opencode": {
                "base_url": settings.provider.opencode_base_url,
                "api_key": settings.provider.opencode_api_key,
                "auth_type": AuthType.API_KEY,
            },
            "anthropic": {
                "base_url": settings.provider.anthropic_base_url,
                "api_key": settings.provider.anthropic_api_key,
                "auth_type": AuthType.API_KEY,
            },
            "github-copilot": {
                "base_url": settings.provider.copilot_base_url,
                "api_key": settings.provider.copilot_token,
                "auth_type": AuthType.API_KEY,
            },
        }

        config_data = config_map.get(provider_id, {})
        return ProviderConfig(**config_data)

    async def close_all(self) -> None:
        """Close all provider instances."""
        for provider in self._providers.values():
            try:
                await provider.close()
            except Exception:
                pass
        self._providers.clear()


def get_provider_registry() -> ProviderRegistry:
    """Get the provider registry singleton."""
    return ProviderRegistry.get_instance()


async def get_provider(provider_id: str) -> BaseProvider:
    """Get a provider instance by ID."""
    registry = get_provider_registry()
    registry.discover_providers()
    return await registry.get_provider(provider_id)
