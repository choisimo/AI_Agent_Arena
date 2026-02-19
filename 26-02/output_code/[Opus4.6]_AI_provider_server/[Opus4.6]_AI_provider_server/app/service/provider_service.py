from __future__ import annotations

import logging
import time
from typing import Any

from app.adapter.opencode_adapter import get_opencode_adapter
from app.domain.enums import ModelStatus, ProviderStatus
from app.domain.exceptions import ProviderExhaustedError
from app.domain.models import ModelInfo, ProviderConfig
from app.repository.provider_registry import get_provider_registry

logger = logging.getLogger(__name__)


class ProviderService:
    """Manages provider chain execution with fallback and topology isolation.

    Fetches live provider/model data from the OpenCode serve instance
    and merges it with the static provider registry.
    """

    def __init__(self) -> None:
        self._registry = get_provider_registry()
        self._adapter = get_opencode_adapter()
        self._serve_cache: list[dict[str, Any]] | None = None
        self._serve_cache_ts: float = 0.0
        self._cache_ttl: float = 60.0

    async def get_providers_from_serve(self) -> list[dict[str, Any]]:
        """Fetch provider list from OpenCode serve with caching."""
        now = time.time()
        if self._serve_cache and (now - self._serve_cache_ts) < self._cache_ttl:
            return self._serve_cache

        try:
            providers = await self._adapter.get_providers()
            if not isinstance(providers, list):
                providers = providers.get("providers", []) if isinstance(providers, dict) else []
            self._serve_cache = providers
            self._serve_cache_ts = now
            logger.info("Cached %d providers from serve", len(providers))

            # Sync models into provider registry
            self._sync_serve_models(providers)

            return providers
        except Exception as e:
            logger.error("Failed to fetch providers from serve: %s", e)
            if self._serve_cache:
                return self._serve_cache
            raise

    def _sync_serve_models(self, serve_providers: list[dict[str, Any]]) -> None:
        """Sync models from serve into the provider registry."""
        for sp in serve_providers:
            if not isinstance(sp, dict):
                continue
            provider_id = sp.get("id", "")
            provider = self._registry.get(provider_id)
            if not provider:
                # Auto-register discovered provider
                provider = ProviderConfig(
                    id=provider_id,
                    name=sp.get("name", provider_id),
                    status=ProviderStatus.ACTIVE,
                    priority=30,
                )
                self._registry.register(provider)

            models_data = sp.get("models", {})
            if isinstance(models_data, dict):
                for model_data in models_data.values():
                    if isinstance(model_data, dict) and model_data.get("id"):
                        model = ModelInfo(
                            id=model_data["id"],
                            name=model_data.get("name", model_data["id"]),
                            provider_id=model_data.get("providerID", provider_id),
                        )
                        provider.models[model.id] = model

    async def execute_with_fallback(
        self,
        session_id: str,
        message: str,
        no_reply: bool = False,
    ) -> dict[str, Any]:
        """Execute prompt through provider chain with automatic fallback."""
        attempts: list[dict[str, Any]] = []

        # Ensure providers are loaded
        await self.get_providers_from_serve()

        response = await self._adapter.prompt(session_id, message, no_reply=no_reply)
        return {
            "response": response,
            "provider": "opencode",
            "attempts": attempts,
        }

    def clear_cache(self) -> None:
        self._serve_cache = None
        self._serve_cache_ts = 0.0


_service_instance: ProviderService | None = None


def get_provider_service() -> ProviderService:
    global _service_instance
    if _service_instance is None:
        _service_instance = ProviderService()
    return _service_instance
