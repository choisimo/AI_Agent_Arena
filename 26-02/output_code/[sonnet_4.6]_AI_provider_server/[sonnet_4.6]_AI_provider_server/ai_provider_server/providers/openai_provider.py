"""OpenAI provider (OpenAI-compatible API)."""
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


class OpenAIProvider(BaseProvider):
    """
    OpenAI provider.
    Auth: API key (Bearer token).
    Topology note: Uses api.openai.com — distinct from Copilot/Anthropic/etc.
    """

    provider_type = ProviderType.OPENAI
    auth_method = AuthMethod.API_KEY
    default_base_url = "https://api.openai.com/v1"

    def __init__(self, credential: ProviderCredential) -> None:
        super().__init__(credential)
        self._client: httpx.AsyncClient | None = None

    def _validate_credential(self) -> None:
        pass

    def is_available(self) -> bool:
        return bool(self.credential.api_key)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(120.0, connect=10.0),
            )
        return self._client

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {
            "Authorization": f"Bearer {self.credential.api_key}",
            "Content-Type": "application/json",
        }
        if self.credential.extra.get("org_id"):
            headers["OpenAI-Organization"] = self.credential.extra["org_id"]
        return headers

    async def chat_completions(
        self,
        messages: list[dict[str, Any]],
        model: str,
        stream: bool = False,
        **kwargs: Any,
    ) -> ProviderResponse | AsyncGenerator[str, None]:
        if not self.is_available():
            raise AuthError("OpenAI API key not configured.")

        if "/" in model:
            model = model.split("/", 1)[1]

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": stream,
        }
        for key in ("temperature", "max_tokens", "top_p", "stop", "n", "presence_penalty", "frequency_penalty"):
            if kwargs.get(key) is not None:
                payload[key] = kwargs[key]

        url = f"{self.base_url}/chat/completions"
        client = await self._get_client()

        if stream:
            return self._stream(client, url, payload)

        try:
            response = await client.post(url, headers=self._headers(), json=payload)
        except httpx.ConnectError as exc:
            raise ConnectionError.from_exception(exc, "OpenAI") from exc
        except httpx.TimeoutException as exc:
            raise TimeoutError("OpenAI request", 120_000) from exc

        if response.status_code in (401, 403):
            raise AuthError(f"OpenAI auth error: {response.text}")
        if response.status_code == 429:
            raise RateLimitError(int(response.headers.get("retry-after", 60)))
        if response.status_code >= 400:
            raise UpstreamError("OpenAI", response.text, response.status_code)

        data = response.json()
        return self._parse_response(data, model)

    async def _stream(
        self,
        client: httpx.AsyncClient,
        url: str,
        payload: dict[str, Any],
    ) -> AsyncGenerator[str, None]:
        async with client.stream("POST", url, headers=self._headers(), json=payload) as resp:
            if resp.status_code in (401, 403):
                raise AuthError(f"OpenAI auth error: {resp.status_code}")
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

    async def list_models(self) -> list[dict[str, Any]]:
        if not self.is_available():
            return []
        client = await self._get_client()
        try:
            response = await client.get(f"{self.base_url}/models", headers=self._headers())
            response.raise_for_status()
            return response.json().get("data", [])
        except Exception:
            return []

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
