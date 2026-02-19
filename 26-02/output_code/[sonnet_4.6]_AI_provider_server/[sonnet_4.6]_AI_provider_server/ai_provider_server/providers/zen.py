"""OpenCode Zen provider (free models, OpenAI-compatible)."""
from __future__ import annotations

import time
from collections.abc import AsyncGenerator
from typing import Any

import httpx

from ..domain.enums import AuthMethod, ProviderType
from ..domain.exceptions import (
    AuthError,
    ConnectionError,
    RateLimitError,
    TimeoutError,
    UpstreamError,
)
from ..domain.value_objects import ModelRef, ProviderCredential, TokenUsage
from .base import BaseProvider, ProviderResponse


class ZenProvider(BaseProvider):
    """
    OpenCode Zen provider: free models via OpenAI-compatible API.
    Auth method: API key (default: 'public').
    """

    provider_type = ProviderType.ZEN
    auth_method = AuthMethod.API_KEY
    default_base_url = "https://opencode.ai/zen/v1"

    def __init__(self, credential: ProviderCredential) -> None:
        super().__init__(credential)
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(120.0, connect=10.0),
            )
        return self._client

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.credential.api_key or 'public'}",
            "Content-Type": "application/json",
        }

    async def chat_completions(
        self,
        messages: list[dict[str, Any]],
        model: str,
        stream: bool = False,
        **kwargs: Any,
    ) -> ProviderResponse | AsyncGenerator[str, None]:
        if "/" in model:
            model = model.split("/", 1)[1]

        payload: dict[str, Any] = {
            "model": model,
            "messages": self._convert_messages(messages),
            "stream": stream,
        }
        for key in ("temperature", "max_tokens", "top_p", "stop"):
            if kwargs.get(key) is not None:
                payload[key] = kwargs[key]

        url = f"{self.base_url}/chat/completions"
        client = await self._get_client()

        if stream:
            return self._stream(client, url, payload)

        try:
            response = await client.post(url, headers=self._headers(), json=payload)
        except httpx.ConnectError as exc:
            raise ConnectionError.from_exception(exc, "Zen") from exc
        except httpx.TimeoutException as exc:
            raise TimeoutError("Zen request", 120_000) from exc

        if response.status_code == 401:
            raise AuthError(f"Zen auth error: {response.text}")
        if response.status_code == 429:
            raise RateLimitError(int(response.headers.get("retry-after", 60)))
        if response.status_code >= 400:
            raise UpstreamError("Zen", response.text, response.status_code)

        data = response.json()
        return self._parse_response(data, model)

    async def _stream(
        self,
        client: httpx.AsyncClient,
        url: str,
        payload: dict[str, Any],
    ) -> AsyncGenerator[str, None]:
        async with client.stream("POST", url, headers=self._headers(), json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.strip():
                    continue
                if line.startswith("data: "):
                    data = line[6:]
                    if data == "[DONE]":
                        yield f"{line}\n"
                        break
                    yield f"{line}\n"

    def _parse_response(self, data: dict[str, Any], model: str) -> ProviderResponse:
        choice = (data.get("choices") or [{}])[0]
        text = choice.get("message", {}).get("content", "") or ""
        finish_reason = choice.get("finish_reason", "stop") or "stop"
        usage_raw = data.get("usage", {})
        usage = TokenUsage(
            prompt_tokens=usage_raw.get("prompt_tokens", 0),
            completion_tokens=usage_raw.get("completion_tokens", 0),
            total_tokens=usage_raw.get("total_tokens", 0),
        )
        return ProviderResponse(
            text=text,
            model_ref=ModelRef(provider_id=self.provider_id, model_id=model),
            usage=usage,
            raw=data,
            finish_reason=finish_reason,
        )

    def _convert_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        converted = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if isinstance(content, str):
                if content:
                    converted.append({"role": role, "content": content})
            elif isinstance(content, list):
                text_parts = [p.get("text", "") for p in content if p.get("type") == "text"]
                if text_parts:
                    converted.append({"role": role, "content": "\n".join(text_parts)})
        return converted

    async def list_models(self) -> list[dict[str, Any]]:
        client = await self._get_client()
        try:
            response = await client.get(
                f"{self.base_url}/models",
                headers=self._headers(),
            )
            response.raise_for_status()
            data = response.json()
            return data.get("data", [])
        except Exception:
            return []

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
