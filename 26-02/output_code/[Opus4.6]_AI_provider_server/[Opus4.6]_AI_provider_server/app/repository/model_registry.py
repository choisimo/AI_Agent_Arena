from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from app.config import get_settings
from app.domain.enums import ModelStatus
from app.domain.models import ModelInfo

logger = logging.getLogger(__name__)


class ModelRegistry:
    """Fetches and caches model information from models.dev with auto-refresh.

    Filters deprecated models to prevent usage of outdated models.
    Supports multiple provider namespaces to avoid topology conflicts.
    """

    def __init__(self) -> None:
        self._models: dict[str, ModelInfo] = {}
        self._last_fetch: float = 0.0
        self._lock = asyncio.Lock()
        self._http_client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._http_client is None:
            settings = get_settings()
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(30.0, connect=10.0),
                follow_redirects=True,
            )
        return self._http_client

    async def refresh(self, force: bool = False) -> dict[str, ModelInfo]:
        settings = get_settings()
        now = time.time()

        if not force and self._models and (now - self._last_fetch) < settings.model_registry.cache_ttl:
            return self._models

        async with self._lock:
            # Double-check after acquiring lock
            if not force and self._models and (time.time() - self._last_fetch) < settings.model_registry.cache_ttl:
                return self._models

            try:
                client = await self._get_client()
                response = await client.get(settings.model_registry.models_dev_url)
                response.raise_for_status()
                data = response.json()

                self._models = self._parse_models(data)
                self._last_fetch = time.time()
                logger.info("Model registry refreshed: %d models loaded", len(self._models))
            except httpx.HTTPStatusError as e:
                logger.error("Failed to fetch models: HTTP %d", e.response.status_code)
                if not self._models:
                    raise
            except Exception as e:
                logger.error("Failed to fetch models: %s", e)
                if not self._models:
                    raise

        return self._models

    def _parse_models(self, data: dict[str, Any]) -> dict[str, ModelInfo]:
        models: dict[str, ModelInfo] = {}

        for provider_id, provider_data in data.items():
            if not isinstance(provider_data, dict):
                continue
            provider_models = provider_data.get("models", {})
            if not isinstance(provider_models, dict):
                continue

            for model_id, model_data in provider_models.items():
                if not isinstance(model_data, dict):
                    continue

                cost = model_data.get("cost", {}) or {}
                input_cost = cost.get("input", 0) or 0
                output_cost = cost.get("output", 0) or 0
                is_free = input_cost == 0

                limit = model_data.get("limit", {}) or {}
                modalities = model_data.get("modalities", {}) or {}

                raw_status = str(model_data.get("status", "active")).lower()
                if raw_status == "deprecated":
                    status = ModelStatus.DEPRECATED
                elif raw_status == "preview":
                    status = ModelStatus.PREVIEW
                elif raw_status in ("unavailable", "disabled"):
                    status = ModelStatus.UNAVAILABLE
                else:
                    status = ModelStatus.ACTIVE

                model = ModelInfo(
                    id=model_id,
                    name=model_data.get("name", model_id),
                    provider_id=provider_id,
                    context_length=limit.get("context", 8192),
                    is_free=is_free,
                    input_cost=float(input_cost),
                    output_cost=float(output_cost),
                    capabilities={
                        "text": "text" in modalities.get("input", []),
                        "vision": "image" in modalities.get("input", []),
                        "audio": "audio" in modalities.get("input", []),
                        "tool_call": bool(model_data.get("tool_call", False)),
                        "reasoning": bool(model_data.get("reasoning", False)),
                    },
                    status=status,
                    raw_data=model_data,
                )

                # Use qualified key: provider_id/model_id
                qualified_key = f"{provider_id}/{model_id}"
                models[qualified_key] = model
                # Also store by bare model_id for lookup convenience
                if model_id not in models:
                    models[model_id] = model

        return models

    def get(self, model_id: str) -> ModelInfo | None:
        if "/" in model_id:
            return self._models.get(model_id)
        return self._models.get(model_id)

    def get_all(self) -> dict[str, ModelInfo]:
        return self._models

    def get_free(self) -> dict[str, ModelInfo]:
        settings = get_settings()
        result: dict[str, ModelInfo] = {}
        for k, v in self._models.items():
            if v.is_free and v.is_available:
                if settings.model_registry.block_deprecated and v.is_deprecated:
                    continue
                result[k] = v
        return result

    def get_active(self) -> dict[str, ModelInfo]:
        settings = get_settings()
        return {
            k: v
            for k, v in self._models.items()
            if v.is_available and not (settings.model_registry.block_deprecated and v.is_deprecated)
        }

    def get_by_provider(self, provider_id: str) -> dict[str, ModelInfo]:
        return {k: v for k, v in self._models.items() if v.provider_id == provider_id and "/" in k}

    async def close(self) -> None:
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None


_registry_instance: ModelRegistry | None = None


def get_model_registry() -> ModelRegistry:
    global _registry_instance
    if _registry_instance is None:
        _registry_instance = ModelRegistry()
    return _registry_instance
