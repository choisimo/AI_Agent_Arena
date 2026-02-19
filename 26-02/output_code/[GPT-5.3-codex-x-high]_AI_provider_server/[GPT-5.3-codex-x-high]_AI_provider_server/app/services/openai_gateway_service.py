from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from app.dto.openai_dto import ChatCompletionRequest
from app.infrastructure.http.provider_http_client import ProviderHttpClient
from app.services.model_catalog_service import ModelCatalogService
from app.services.provider_auth_service import ProviderAuthService
from app.services.provider_registry_service import ProviderRegistryService


class OpenAIGatewayService:
    """Service that exposes OpenAI-compatible operations across provider backends."""

    def __init__(
        self,
        model_catalog_service: ModelCatalogService,
        provider_registry_service: ProviderRegistryService,
        provider_auth_service: ProviderAuthService,
        provider_http_client: ProviderHttpClient,
    ):
        self._model_catalog_service = model_catalog_service
        self._provider_registry_service = provider_registry_service
        self._provider_auth_service = provider_auth_service
        self._provider_http_client = provider_http_client

    async def list_models(self) -> list[dict[str, Any]]:
        models = await self._model_catalog_service.list_models(include_deprecated=False)
        return [model.to_openai_model() for model in models]

    async def get_model(self, model_id: str) -> dict[str, Any]:
        model = await self._model_catalog_service.resolve_model(model_id)
        return model.to_openai_model()

    async def chat_completions(self, request: ChatCompletionRequest) -> dict[str, Any]:
        model = await self._model_catalog_service.resolve_model(request.model)
        provider = self._provider_registry_service.get_provider(model.provider_id)

        headers, query_params = self._provider_auth_service.build(
            provider.auth,
            extra_headers=provider.extra_headers,
        )
        headers.setdefault("Content-Type", "application/json")
        headers.setdefault("Accept", "application/json")

        payload = request.to_upstream_payload(provider_model_id=model.id)
        payload["stream"] = False

        return await self._provider_http_client.chat_completions(
            provider=provider,
            payload=payload,
            headers=headers,
            query_params=query_params,
        )

    async def stream_chat_completions(
        self,
        request: ChatCompletionRequest,
    ) -> AsyncGenerator[str, None]:
        model = await self._model_catalog_service.resolve_model(request.model)
        provider = self._provider_registry_service.get_provider(model.provider_id)

        headers, query_params = self._provider_auth_service.build(
            provider.auth,
            extra_headers=provider.extra_headers,
        )
        headers.setdefault("Content-Type", "application/json")
        headers.setdefault("Accept", "text/event-stream")

        payload = request.to_upstream_payload(provider_model_id=model.id)
        payload["stream"] = True

        return await self._provider_http_client.stream_chat_completions(
            provider=provider,
            payload=payload,
            headers=headers,
            query_params=query_params,
        )
