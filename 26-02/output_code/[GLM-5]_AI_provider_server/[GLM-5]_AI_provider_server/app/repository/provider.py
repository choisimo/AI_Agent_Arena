"""Provider repository for managing provider entities."""

import asyncio
from typing import Any

import httpx

from app.config.settings import get_settings
from app.domain.provider import Provider, ProviderConfig, ProviderModel, ProviderTopology
from app.domain.base import Capabilities, ContextWindow, Cost, ProviderStatus
from app.repository.base import BaseRepository, InMemoryRepository


class ProviderRepository(BaseRepository[Provider, str]):
    """Repository for provider entities."""

    def __init__(self) -> None:
        self._cache: InMemoryRepository[Provider, str] = InMemoryRepository()
        self._topology: ProviderTopology = ProviderTopology()
        self._http_client: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()
        self._last_fetch: float = 0

    async def _get_client(self) -> httpx.AsyncClient:
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(timeout=120.0)
        return self._http_client

    async def get_by_id(self, id: str) -> Provider | None:
        return await self._cache.get_by_id(id)

    async def get_all(self) -> list[Provider]:
        return await self._cache.get_all()

    async def save(self, entity: Provider) -> Provider:
        result = await self._cache.save(entity)
        self._topology.add_provider(entity)
        return result

    async def delete(self, id: str) -> bool:
        result = await self._cache.delete(id)
        if result:
            self._topology.remove_provider(id)
        return result

    async def exists(self, id: str) -> bool:
        return await self._cache.exists(id)

    async def get_topology(self) -> ProviderTopology:
        """Get the provider topology."""
        return self._topology

    async def fetch_from_models_dev(self, force: bool = False) -> dict[str, Provider]:
        """Fetch providers from models.dev API."""
        import time

        settings = get_settings()
        current_time = time.time()

        if not force and (current_time - self._last_fetch) < settings.model_registry.refresh_interval:
            return {p.id: p for p in await self.get_all()}

        async with self._lock:
            if not force and (current_time - self._last_fetch) < settings.model_registry.refresh_interval:
                return {p.id: p for p in await self.get_all()}

            client = await self._get_client()
            response = await client.get(settings.model_registry.models_dev_url)
            response.raise_for_status()
            data = response.json()

            providers = self._parse_providers(data)
            for provider in providers.values():
                await self.save(provider)

            self._last_fetch = current_time
            return providers

    def _parse_providers(self, data: dict[str, Any]) -> dict[str, Provider]:
        """Parse providers from models.dev API response."""
        providers: dict[str, Provider] = {}

        for provider_id, provider_data in data.items():
            if not isinstance(provider_data, dict):
                continue

            models_data = provider_data.get("models", {})
            if not models_data:
                continue

            provider = Provider(
                id=provider_id,
                name=provider_id,
                display_name=provider_data.get("name", provider_id),
                description=provider_data.get("description", ""),
                config=ProviderConfig(
                    base_url=provider_data.get("base_url", ""),
                ),
                status=ProviderStatus.ACTIVE,
                priority=self._get_provider_priority(provider_id),
            )

            for model_id, model_data in models_data.items():
                if not isinstance(model_data, dict):
                    continue

                model = self._parse_model(provider_id, model_id, model_data)
                provider.add_model(model)

            providers[provider_id] = provider

        return providers

    def _parse_model(
        self, provider_id: str, model_id: str, data: dict[str, Any]
    ) -> ProviderModel:
        """Parse a model from API data."""
        cost_data = data.get("cost", {})
        input_cost = cost_data.get("input", 0) or 0
        output_cost = cost_data.get("output", 0) or 0

        limit_data = data.get("limit", {})
        modalities = data.get("modalities", {})

        return ProviderModel(
            id=model_id,
            name=data.get("name", model_id),
            provider_id=provider_id,
            cost=Cost(
                input_per_token=input_cost,
                output_per_token=output_cost,
            ),
            context_window=ContextWindow(
                max_input_tokens=limit_data.get("context", 8192),
                max_output_tokens=limit_data.get("output", 4096),
            ),
            capabilities=Capabilities(
                supports_text="text" in modalities.get("input", []),
                supports_vision="image" in modalities.get("input", []),
                supports_audio="audio" in modalities.get("input", []),
                supports_tool_call=data.get("tool_call", False),
                supports_reasoning=data.get("reasoning", False),
            ),
            status=data.get("status", "active"),
        )

    def _get_provider_priority(self, provider_id: str) -> int:
        """Get priority for a provider based on settings."""
        settings = get_settings()
        try:
            return settings.default_providers.index(provider_id)
        except ValueError:
            return 100

    async def close(self) -> None:
        """Close HTTP client."""
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None


# Singleton instance
_repository_instance: ProviderRepository | None = None


def get_provider_repository() -> ProviderRepository:
    """Get the provider repository singleton."""
    global _repository_instance
    if _repository_instance is None:
        _repository_instance = ProviderRepository()
    return _repository_instance
