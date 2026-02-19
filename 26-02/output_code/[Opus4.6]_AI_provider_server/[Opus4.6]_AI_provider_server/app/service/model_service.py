from __future__ import annotations

import logging
from typing import Any

from app.config import get_settings
from app.domain.enums import ModelStatus
from app.domain.exceptions import ModelDeprecatedError, ModelNotFoundError
from app.domain.models import ModelInfo
from app.repository.model_registry import get_model_registry
from app.repository.provider_registry import get_provider_registry

logger = logging.getLogger(__name__)

# Preferred model ordering per provider for default resolution
_PREFERRED_MODELS: dict[str, list[str]] = {
    "github-copilot": ["gpt-4.1", "gpt-4o", "gpt-5-mini"],
    "copilot": ["gpt-4.1", "gpt-4o", "gpt-5-mini"],
    "opencode": [],
}

_PREFERRED_PROVIDER_ORDER = ["github-copilot", "copilot", "opencode", "zen"]


class ModelService:
    """Resolves model identifiers, checks deprecation, and provides defaults.

    Topology-aware: uses qualified model IDs (provider/model) to prevent
    collisions between providers that may share model names.
    """

    def __init__(self) -> None:
        self._registry = get_model_registry()
        self._provider_registry = get_provider_registry()

    async def resolve_model(self, model: str | None) -> dict[str, str]:
        """Resolve a model string to {provider_id, model_id}.

        Supports formats:
        - "provider_id/model_id" (explicit)
        - "model_id" (searches active providers)
        - None/empty (returns default)
        """
        if not model or not model.strip():
            return await self.get_default_model()

        trimmed = model.strip()

        # Explicit provider/model format
        if "/" in trimmed:
            provider_id, model_id = trimmed.split("/", 1)
            if provider_id and model_id:
                await self._check_deprecated(model_id, provider_id)
                return {"provider_id": provider_id, "model_id": model_id}

        # Search by bare model ID across providers
        await self._registry.refresh()
        model_info = self._registry.get(trimmed)
        if model_info:
            await self._check_deprecated(model_info.id, model_info.provider_id)
            return {"provider_id": model_info.provider_id, "model_id": model_info.id}

        # Search providers fetched from opencode adapter
        active_providers = self._provider_registry.get_active()
        for provider in active_providers:
            for m in provider.models.values():
                if m.id == trimmed:
                    return {"provider_id": provider.id, "model_id": m.id}

        logger.warning("Model '%s' not found, falling back to default", model)
        return await self.get_default_model()

    async def get_default_model(self) -> dict[str, str]:
        """Get the default model based on provider priority and preference."""
        active_providers = self._provider_registry.get_active()

        if not active_providers:
            raise ModelNotFoundError("No providers available")

        # Try preferred order first
        ordered = []
        for pid in _PREFERRED_PROVIDER_ORDER:
            p = self._provider_registry.get(pid)
            if p and p.is_active:
                ordered.append(p)
        for p in active_providers:
            if p.id not in _PREFERRED_PROVIDER_ORDER:
                ordered.append(p)

        for provider in ordered:
            preferred = _PREFERRED_MODELS.get(provider.id, [])
            # Try preferred models
            for model_id in preferred:
                if model_id in provider.models:
                    m = provider.models[model_id]
                    if m.is_available:
                        logger.info("Default model: %s/%s", provider.id, m.id)
                        return {"provider_id": provider.id, "model_id": m.id}
            # Fall back to first available model
            for m in provider.models.values():
                if m.is_available:
                    logger.info("Default model: %s/%s", provider.id, m.id)
                    return {"provider_id": provider.id, "model_id": m.id}

        # Last resort: use first provider with any model
        await self._registry.refresh()
        all_models = self._registry.get_active()
        if all_models:
            first = next(iter(all_models.values()))
            return {"provider_id": first.provider_id, "model_id": first.id}

        raise ModelNotFoundError("No models available from any provider")

    async def find_model(self, model_id: str) -> ModelInfo | None:
        await self._registry.refresh()
        return self._registry.get(model_id)

    async def _check_deprecated(self, model_id: str, provider_id: str) -> None:
        settings = get_settings()
        if not settings.model_registry.block_deprecated:
            return
        await self._registry.refresh()
        qualified = f"{provider_id}/{model_id}"
        model_info = self._registry.get(qualified) or self._registry.get(model_id)
        if model_info and model_info.is_deprecated:
            raise ModelDeprecatedError(model_id)


_service_instance: ModelService | None = None


def get_model_service() -> ModelService:
    global _service_instance
    if _service_instance is None:
        _service_instance = ModelService()
    return _service_instance
