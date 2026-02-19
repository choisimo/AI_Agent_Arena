from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from typing import Any

import httpx

from app.adapter.base import BaseProviderAdapter
from app.adapter.http_client import get_http_client_manager
from app.config import get_settings
from app.domain.exceptions import (
    ConnectionError as ProviderConnectionError,
    RateLimitError,
    UpstreamError,
)
from app.repository.model_registry import get_model_registry

logger = logging.getLogger(__name__)


class ZenAdapter(BaseProviderAdapter):
    """Adapter for OpenCode Zen free models.

    Proxies requests to the Zen API, filtering for free models only.
    Supports both streaming and non-streaming chat completions.
    """

    @property
    def provider_id(self) -> str:
        return "zen"

    def _get_client(self) -> httpx.AsyncClient:
        return get_http_client_manager().get_client(
            "zen",
            timeout=120.0,
            connect_timeout=30.0,
        )

    def _build_headers(self) -> dict[str, str]:
        settings = get_settings()
        return {
            "Authorization": f"Bearer {settings.zen.api_key}",
            "Content-Type": "application/json",
        }

    def _convert_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        converted: list[dict[str, Any]] = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if isinstance(content, str):
                if content:
                    converted.append({"role": role, "content": content})
            elif isinstance(content, list):
                text_parts: list[str] = []
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        text_parts.append(part.get("text", ""))
                if text_parts:
                    converted.append({"role": role, "content": "\n".join(text_parts)})
        return converted

    async def chat_completion(
        self,
        model: str,
        messages: list[dict[str, Any]],
        stream: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any] | AsyncGenerator[str, None]:
        settings = get_settings()
        client = self._get_client()

        # Strip provider prefix
        bare_model = model.split("/", 1)[1] if "/" in model else model

        # Validate model exists and is free
        registry = get_model_registry()
        model_info = registry.get(bare_model) or registry.get(f"opencode/{bare_model}")
        if model_info and not model_info.is_free and settings.zen.free_only:
            raise ValueError(f"Model '{bare_model}' is not a free model")

        payload: dict[str, Any] = {
            "model": bare_model,
            "messages": self._convert_messages(messages),
            "stream": stream,
        }
        for key in ("temperature", "max_tokens", "top_p", "stop"):
            if key in kwargs and kwargs[key] is not None:
                payload[key] = kwargs[key]

        url = f"{settings.zen.api_base}/chat/completions"

        if stream:
            return self._stream_response(client, url, payload)

        try:
            response = await client.post(url, headers=self._build_headers(), json=payload)
            if response.status_code == 429:
                raise RateLimitError(int(response.headers.get("retry-after", "60")))
            if response.status_code >= 400:
                raise UpstreamError("Zen", response.text, response.status_code)
            return response.json()
        except httpx.ConnectError as e:
            raise ProviderConnectionError("Zen", str(e))

    async def _stream_response(
        self,
        client: httpx.AsyncClient,
        url: str,
        payload: dict[str, Any],
    ) -> AsyncGenerator[str, None]:
        async with client.stream("POST", url, headers=self._build_headers(), json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                if line.startswith("data: "):
                    data = line[6:]
                    if data == "[DONE]":
                        yield f"{line}\n"
                        break
                    yield f"{line}\n"

    async def list_models(self) -> list[dict[str, Any]]:
        registry = get_model_registry()
        await registry.refresh()
        free_models = registry.get_free()
        return [m.to_openai_model() for m in free_models.values() if m.provider_id == "opencode"]

    async def health_check(self) -> dict[str, Any]:
        try:
            models = await self.list_models()
            return {"status": "ok", "models_count": len(models)}
        except Exception as e:
            return {"status": "error", "error": str(e)}

    async def close(self) -> None:
        await get_http_client_manager().close_client("zen")


_adapter_instance: ZenAdapter | None = None


def get_zen_adapter() -> ZenAdapter:
    global _adapter_instance
    if _adapter_instance is None:
        _adapter_instance = ZenAdapter()
    return _adapter_instance
