"""Model registry service for managing model metadata."""

import asyncio
import time
from typing import Any

import structlog

from app.config.settings import get_settings
from app.domain.provider import Provider, ProviderModel
from app.repository.provider import get_provider_repository

logger = structlog.get_logger()


class ModelRegistry:
    """Service for managing AI model metadata with auto-refresh."""

    _instance: "ModelRegistry | None" = None

    def __init__(self) -> None:
        self._models: dict[str, ProviderModel] = {}
        self._providers: dict[str, Provider] = {}
        self._last_refresh: float = 0
        self._lock = asyncio.Lock()
        self._refresh_task: asyncio.Task | None = None

    @classmethod
    def get_instance(cls) -> "ModelRegistry":
        """Get singleton instance."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def initialize(self) -> None:
        """Initialize the registry with auto-refresh."""
        settings = get_settings()

        # Initial fetch
        await self.refresh()

        # Start auto-refresh if enabled
        if settings.model_registry.auto_refresh:
            self._start_auto_refresh()

    async def refresh(self, force: bool = False) -> dict[str, Provider]:
        """Refresh model registry from source."""
        settings = get_settings()
        current_time = time.time()

        if not force and (current_time - self._last_refresh) < settings.model_registry.refresh_interval:
            return self._providers

        async with self._lock:
            if not force and (current_time - self._last_refresh) < settings.model_registry.refresh_interval:
                return self._providers

            logger.info("Refreshing model registry")

            repo = get_provider_repository()
            providers = await repo.fetch_from_models_dev(force)

            # Update caches
            self._providers = providers
            self._models.clear()

            for provider in providers.values():
                for model in provider.models.values():
                    key = f"{provider.id}/{model.id}"
                    self._models[key] = model
                    self._models[model.id] = model  # Also index by model ID only

            self._last_refresh = current_time
            logger.info("Model registry refreshed", model_count=len(self._models), provider_count=len(providers))

            return providers

    def get_model(self, model_id: str) -> ProviderModel | None:
        """Get a model by ID (supports provider/model format)."""
        return self._models.get(model_id)

    def get_all_models(self) -> list[ProviderModel]:
        """Get all models."""
        # Return unique models (by full ID)
        seen = set()
        models = []
        for key, model in self._models.items():
            if "/" in key and model.id not in seen:
                seen.add(model.id)
                models.append(model)
        return models

    def get_free_models(self) -> list[ProviderModel]:
        """Get all free models."""
        return [m for m in self.get_all_models() if m.is_free and m.status != "deprecated"]

    def get_models_by_provider(self, provider_id: str) -> list[ProviderModel]:
        """Get models for a specific provider."""
        provider = self._providers.get(provider_id)
        if provider:
            return list(provider.models.values())
        return []

    def get_provider(self, provider_id: str) -> Provider | None:
        """Get a provider by ID."""
        return self._providers.get(provider_id)

    def get_all_providers(self) -> list[Provider]:
        """Get all providers."""
        return list(self._providers.values())

    def find_model(self, model_id: str) -> tuple[Provider, ProviderModel] | None:
        """Find a model and its provider."""
        model = self.get_model(model_id)
        if model:
            provider = self._providers.get(model.provider_id)
            if provider:
                return provider, model
        return None

    def resolve_model_string(self, model: str) -> tuple[str, str] | None:
        """Resolve model string to (provider_id, model_id)."""
        if "/" in model:
            provider_id, model_id = model.split("/", 1)
            return provider_id, model_id

        # Search for model across providers
        for provider in self.get_all_providers():
            if model in provider.models:
                return provider.id, model

        return None

    def _start_auto_refresh(self) -> None:
        """Start background auto-refresh task."""
        if self._refresh_task is not None:
            return

        async def refresh_loop() -> None:
            settings = get_settings()
            while True:
                await asyncio.sleep(settings.model_registry.refresh_interval)
                try:
                    await self.refresh()
                except Exception as e:
                    logger.error("Auto-refresh failed", error=str(e))

        self._refresh_task = asyncio.create_task(refresh_loop())

    async def close(self) -> None:
        """Stop auto-refresh and cleanup."""
        if self._refresh_task:
            self._refresh_task.cancel()
            try:
                await self._refresh_task
            except asyncio.CancelledError:
                pass
            self._refresh_task = None

        repo = get_provider_repository()
        await repo.close()


def get_model_registry() -> ModelRegistry:
    """Get the model registry singleton."""
    return ModelRegistry.get_instance()
