"""
Model Registry: fetches live model metadata from models.dev,
filters deprecated models, and provides a unified lookup interface.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from ..config import get_settings
from ..domain.entities import ModelInfo
from ..domain.enums import ModelStatus

logger = logging.getLogger(__name__)


class ModelRegistry:
    """
    Fetches and caches model metadata from models.dev API.
    Automatically filters deprecated/disabled models.
    Thread-safe with asyncio lock.
    """

    def __init__(self) -> None:
        self._models: dict[str, ModelInfo] = {}
        self._last_fetch: float = 0.0
        self._lock = asyncio.Lock()
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            settings = get_settings()
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(30.0, connect=10.0),
            )
        return self._client

    async def refresh(self, force: bool = False) -> dict[str, ModelInfo]:
        settings = get_settings()
        now = time.time()
        ttl = settings.model_registry.cache_ttl

        if not force and self._models and (now - self._last_fetch) < ttl:
            return self._models

        async with self._lock:
            if not force and self._models and (now - self._last_fetch) < ttl:
                return self._models

            try:
                client = await self._get_client()
                response = await client.get(settings.model_registry.dev_url)
                response.raise_for_status()
                data = response.json()
                self._models = self._parse(data)
                self._last_fetch = time.time()
                logger.info(
                    "Model registry refreshed",
                    extra={"total": len(self._models), "active": len(self.get_active())},
                )
            except httpx.HTTPStatusError as exc:
                logger.error(f"Failed to fetch models: HTTP {exc.response.status_code}")
                if not self._models:
                    raise RuntimeError(
                        f"Failed to fetch models from {settings.model_registry.dev_url}: "
                        f"HTTP {exc.response.status_code}"
                    ) from exc
            except Exception as exc:
                logger.error(f"Failed to fetch models: {exc}")
                if not self._models:
                    raise RuntimeError(
                        f"Failed to fetch models from {settings.model_registry.dev_url}: {exc}"
                    ) from exc

        return self._models

    def _parse(self, data: dict[str, Any]) -> dict[str, ModelInfo]:
        models: dict[str, ModelInfo] = {}

        for provider_key, provider_data in data.items():
            if not isinstance(provider_data, dict):
                continue
            provider_models = provider_data.get("models", {})
            if not isinstance(provider_models, dict):
                continue

            for model_id, model_data in provider_models.items():
                if not isinstance(model_data, dict):
                    continue

                cost = model_data.get("cost", {}) or {}
                input_cost = float(cost.get("input", 0) or 0)
                output_cost = float(cost.get("output", 0) or 0)
                is_free = input_cost == 0

                limit = model_data.get("limit", {}) or {}
                modalities = model_data.get("modalities", {}) or {}
                input_modalities = modalities.get("input", []) or []

                raw_status = model_data.get("status", "active") or "active"
                try:
                    status = ModelStatus(raw_status)
                except ValueError:
                    status = ModelStatus.ACTIVE

                full_id = f"{provider_key}/{model_id}"
                info = ModelInfo(
                    id=model_id,
                    name=model_data.get("name", model_id),
                    provider_id=provider_key,
                    context_length=int(limit.get("context", 8192) or 8192),
                    status=status,
                    is_free=is_free,
                    input_cost_per_token=input_cost,
                    output_cost_per_token=output_cost,
                    capabilities={
                        "text": "text" in input_modalities,
                        "vision": "image" in input_modalities,
                        "audio": "audio" in input_modalities,
                        "tool_call": bool(model_data.get("tool_call", False)),
                        "reasoning": bool(model_data.get("reasoning", False)),
                    },
                    raw_data=model_data,
                )
                models[full_id] = info
                models[model_id] = info

        return models

    def get(self, model_id: str) -> ModelInfo | None:
        """Lookup by 'provider/model' or 'model'."""
        return self._models.get(model_id)

    def get_all(self) -> dict[str, ModelInfo]:
        return {k: v for k, v in self._models.items() if "/" in k}

    def get_active(self) -> dict[str, ModelInfo]:
        return {
            k: v for k, v in self._models.items()
            if "/" in k and v.is_available()
        }

    def get_free(self) -> dict[str, ModelInfo]:
        return {
            k: v for k, v in self._models.items()
            if "/" in k and v.is_free and v.is_available()
        }

    def is_deprecated(self, model_id: str) -> bool:
        info = self.get(model_id)
        if info is None:
            return False
        return info.status == ModelStatus.DEPRECATED

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
