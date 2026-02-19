import logging
import time
from typing import Any

from src.domain.provider import ModelInfo, ProviderRegistry

logger = logging.getLogger(__name__)


class ModelService:
    def __init__(self, registry: ProviderRegistry):
        self._registry = registry

    async def refresh_models(self, force: bool = False) -> dict[str, ModelInfo]:
        return await self._registry.refresh_models(force=force)

    def get_model(self, model_id: str) -> ModelInfo | None:
        return self._registry.get_model(model_id)

    def list_models(
        self,
        provider_id: str | None = None,
        free_only: bool = False,
        include_deprecated: bool = False,
    ) -> list[ModelInfo]:
        if provider_id:
            models = self._registry.get_models_by_provider(provider_id)
        else:
            if include_deprecated:
                models = list(self._registry._models_cache.values())
            elif free_only:
                models = self._registry.get_free_models()
            else:
                models = self._registry.get_active_models()
        return models

    def get_model_as_openai_format(self, model_id: str) -> dict[str, Any] | None:
        model = self.get_model(model_id)
        if not model:
            return None

        return {
            "id": f"{model.provider_id}/{model.id}",
            "object": "model",
            "created": int(time.time()),
            "owned_by": model.provider_id,
            "permission": [],
            "root": model.id,
            "parent": None,
        }

    def list_models_as_openai_format(
        self,
        provider_id: str | None = None,
        free_only: bool = False,
    ) -> dict[str, Any]:
        models = self.list_models(provider_id=provider_id, free_only=free_only)

        return {
            "object": "list",
            "data": [self.get_model_as_openai_format(f"{m.provider_id}/{m.id}") for m in models],
        }

    def get_deprecated_models(self) -> list[ModelInfo]:
        return self._registry.get_deprecated_models()

    def get_cache_info(self) -> dict[str, Any]:
        cache_time = self._registry._models_cache_time
        return {
            "cache_age": int(time.time() - cache_time) if cache_time else 0,
            "models_count": len(self._registry._models_cache),
            "last_refresh": cache_time,
        }
