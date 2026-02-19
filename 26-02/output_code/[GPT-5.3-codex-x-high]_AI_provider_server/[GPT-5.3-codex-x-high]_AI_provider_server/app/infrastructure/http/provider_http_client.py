from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from typing import Any

import httpx

from app.config.settings import Settings
from app.domain.errors import ProviderRequestError
from app.domain.models import ProviderConnectionConfig

logger = logging.getLogger(__name__)


class ProviderHttpClient:
    """HTTP client for upstream AI provider communication."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._client: httpx.AsyncClient | None = None

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            timeout = httpx.Timeout(
                self._settings.request_timeout_seconds,
                connect=self._settings.connect_timeout_seconds,
            )
            self._client = httpx.AsyncClient(timeout=timeout)
        return self._client

    async def fetch_models_payload(
        self,
        provider: ProviderConnectionConfig,
        headers: dict[str, str],
        query_params: dict[str, str],
    ) -> dict[str, Any]:
        source = provider.models_source

        if source.type == "static":
            payload = source.static_payload or {}
            if not isinstance(payload, dict):
                raise ProviderRequestError(provider.id, "Static model payload must be a JSON object")
            return payload

        if source.type == "http_json":
            if not source.url:
                raise ProviderRequestError(provider.id, "models_source.url is required for http_json")
            endpoint = self._build_url(provider.base_url, source.url)
        else:
            endpoint_path = source.url or provider.models_path
            endpoint = self._build_url(provider.base_url, endpoint_path)

        response_json = await self._request_json(
            provider_id=provider.id,
            method="GET",
            url=endpoint,
            headers=headers,
            query=query_params,
        )
        return response_json

    async def chat_completions(
        self,
        provider: ProviderConnectionConfig,
        payload: dict[str, Any],
        headers: dict[str, str],
        query_params: dict[str, str],
    ) -> dict[str, Any]:
        endpoint = self._build_url(provider.base_url, provider.chat_path)
        return await self._request_json(
            provider_id=provider.id,
            method="POST",
            url=endpoint,
            headers=headers,
            query=query_params,
            json_payload=payload,
        )

    async def stream_chat_completions(
        self,
        provider: ProviderConnectionConfig,
        payload: dict[str, Any],
        headers: dict[str, str],
        query_params: dict[str, str],
    ) -> AsyncGenerator[str, None]:
        endpoint = self._build_url(provider.base_url, provider.chat_path)
        client = await self._get_client()

        async def stream_generator() -> AsyncGenerator[str, None]:
            try:
                async with client.stream(
                    "POST",
                    endpoint,
                    headers=headers,
                    params=query_params,
                    json=payload,
                ) as response:
                    if response.status_code >= 400:
                        body = await response.aread()
                        message = body.decode("utf-8", errors="replace")
                        raise ProviderRequestError(
                            provider.id,
                            f"Stream request failed: {message}",
                            status_code=response.status_code,
                        )

                    async for line in response.aiter_lines():
                        if line:
                            yield f"{line}\n"
            except httpx.HTTPError as exc:
                raise ProviderRequestError(provider.id, f"HTTP stream error: {exc}") from exc

        return stream_generator()

    async def _request_json(
        self,
        *,
        provider_id: str,
        method: str,
        url: str,
        headers: dict[str, str],
        query: dict[str, str],
        json_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        client = await self._get_client()

        try:
            response = await client.request(
                method=method,
                url=url,
                headers=headers,
                params=query,
                json=json_payload,
            )
        except httpx.HTTPError as exc:
            raise ProviderRequestError(provider_id, f"HTTP request error: {exc}") from exc

        if response.status_code >= 400:
            raise ProviderRequestError(
                provider_id,
                f"Upstream request failed with status {response.status_code}: {response.text}",
                status_code=response.status_code,
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderRequestError(provider_id, "Upstream response is not valid JSON") from exc

        if not isinstance(payload, dict):
            return {"data": payload}
        return payload

    @staticmethod
    def _build_url(base_url: str, path_or_url: str) -> str:
        candidate = path_or_url.strip()
        if candidate.startswith("http://") or candidate.startswith("https://"):
            return candidate.rstrip("/")
        if candidate.startswith("/"):
            return f"{base_url}{candidate}"
        return f"{base_url}/{candidate}"
