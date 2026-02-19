import asyncio
import logging
import time
from typing import Any

from .base import BaseProvider, ModelInfo, ProviderConfig

logger = logging.getLogger(__name__)


class ProviderRegistry:
    def __init__(self):
        self._providers: dict[str, BaseProvider] = {}
        self._models_cache: dict[str, ModelInfo] = {}
        self._models_cache_time: float = 0
        self._lock = asyncio.Lock()
        self._cache_ttl: float = 3600

    def register(self, provider: BaseProvider) -> None:
        self._providers[provider.provider_id] = provider
        logger.info(f"Registered provider: {provider.provider_id}")

    def unregister(self, provider_id: str) -> None:
        if provider_id in self._providers:
            del self._providers[provider_id]
            logger.info(f"Unregistered provider: {provider_id}")

    def get(self, provider_id: str) -> BaseProvider | None:
        return self._providers.get(provider_id)

    def list_providers(self) -> list[str]:
        return list(self._providers.keys())

    async def refresh_models(self, force: bool = False) -> dict[str, ModelInfo]:
        current_time = time.time()

        if not force and self._models_cache and (current_time - self._models_cache_time) < self._cache_ttl:
            return self._models_cache

        async with self._lock:
            if not force and self._models_cache and (current_time - self._models_cache_time) < self._cache_ttl:
                return self._models_cache

            new_models: dict[str, ModelInfo] = {}

            for provider in self._providers.values():
                try:
                    models = await provider.list_models()
                    for model in models:
                        model_key = f"{provider.provider_id}/{model.id}"
                        new_models[model_key] = model
                    logger.info(f"Loaded {len(models)} models from {provider.provider_id}")
                except Exception as e:
                    logger.error(f"Failed to load models from {provider.provider_id}: {e}")
                    if not self._models_cache:
                        raise

            self._models_cache = new_models
            self._models_cache_time = current_time

            return self._models_cache

    def get_model(self, model_id: str) -> ModelInfo | None:
        if "/" in model_id:
            provider_id, model_id = model_id.split("/", 1)
            model_key = f"{provider_id}/{model_id}"
        else:
            model_key = model_id

        return self._models_cache.get(model_key)

    def get_models_by_provider(self, provider_id: str) -> list[ModelInfo]:
        prefix = f"{provider_id}/"
        return [m for key, m in self._models_cache.items() if key.startswith(prefix)]

    def get_active_models(self) -> list[ModelInfo]:
        return [m for m in self._models_cache.values() if m.status == "active" and not m.deprecated]

    def get_free_models(self) -> list[ModelInfo]:
        return [m for m in self._models_cache.values() if m.is_free and not m.deprecated]

    def get_deprecated_models(self) -> list[ModelInfo]:
        return [m for m in self._models_cache.values() if m.deprecated]

    async def close_all(self) -> None:
        for provider in self._providers.values():
            await provider.close()
        self._providers.clear()
