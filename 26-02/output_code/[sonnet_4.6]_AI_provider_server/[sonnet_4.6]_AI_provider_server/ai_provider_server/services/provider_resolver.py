"""
Provider Resolver Service: resolves model strings to provider/model pairs,
validates against live registry, and prevents use of deprecated models.
"""
from __future__ import annotations

import logging
from functools import lru_cache

from ..domain.entities import ModelInfo
from ..domain.exceptions import ModelDeprecatedError, ModelNotFoundError
from ..domain.value_objects import ModelRef
from ..providers.factory import create_model_registry, create_provider_chain
from ..providers.registry import ModelRegistry

logger = logging.getLogger(__name__)


class ProviderResolverService:
    """
    Resolves a model string (e.g. 'gpt-4o', 'openai/gpt-4o') to a ModelRef,
    checking the live registry for deprecation and availability.
    """

    def __init__(self, registry: ModelRegistry) -> None:
        self._registry = registry

    async def resolve(self, model: str | None) -> ModelRef:
        """
        Resolve a model string to a ModelRef.
        Falls back to the first available model if not found.
        """
        if not model or not model.strip():
            return await self._default_model()

        model = model.strip()

        # Ensure registry is fresh
        await self._registry.refresh()

        info = self._registry.get(model)
        if info:
            self._check_deprecated(info)
            return ModelRef(provider_id=info.provider_id, model_id=info.id)

        # Try stripping provider prefix and searching again
        if "/" in model:
            provider_id, model_id = model.split("/", 1)
            bare_info = self._registry.get(model_id)
            if bare_info and bare_info.provider_id == provider_id:
                self._check_deprecated(bare_info)
                return ModelRef(provider_id=provider_id, model_id=model_id)

        logger.warning(f"Model '{model}' not found in registry, using default.")
        return await self._default_model()

    async def _default_model(self) -> ModelRef:
        """Return the first active model from the chain's available providers."""
        chain = create_provider_chain()
        providers = chain._topology.get_available()

        for provider in providers:
            try:
                models = await provider.list_models()
                for m in models:
                    model_id = m.get("id", "")
                    if not model_id:
                        continue
                    if "/" in model_id:
                        _, model_id = model_id.split("/", 1)
                    info = self._registry.get(model_id)
                    if info and info.is_available():
                        return ModelRef(provider_id=provider.provider_id, model_id=model_id)
                    if not info:
                        return ModelRef(provider_id=provider.provider_id, model_id=model_id)
            except Exception as exc:
                logger.debug(f"Could not list models from {provider.provider_id}: {exc}")
                continue

        raise ModelNotFoundError("(default)")

    def _check_deprecated(self, info: ModelInfo) -> None:
        from ..domain.enums import ModelStatus
        if info.status == ModelStatus.DEPRECATED:
            raise ModelDeprecatedError(
                f"{info.provider_id}/{info.id}",
                replacement=info.raw_data.get("replacement"),
            )

    async def list_available(self) -> list[dict]:
        await self._registry.refresh()
        return [
            {
                "id": f"{m.provider_id}/{m.id}",
                "name": m.name,
                "provider_id": m.provider_id,
                "status": m.status.value,
                "is_free": m.is_free,
                "context_length": m.context_length,
                "capabilities": m.capabilities,
            }
            for m in self._registry.get_active().values()
        ]


@lru_cache(maxsize=1)
def get_provider_resolver() -> ProviderResolverService:
    return ProviderResolverService(create_model_registry())
