"""Anthropic provider (Claude models)."""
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

_ANTHROPIC_VERSION = "2023-06-01"


class AnthropicProvider(BaseProvider):
    """
    Anthropic (Claude) provider.
    Auth: x-api-key header.
    Topology note: Uses api.anthropic.com with Anthropic-specific message format.
    """

    provider_type = ProviderType.ANTHROPIC
    auth_method = AuthMethod.API_KEY
    default_base_url = "https://api.anthropic.com"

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
        return {
            "x-api-key": self.credential.api_key or "",
            "anthropic-version": _ANTHROPIC_VERSION,
            "Content-Type": "application/json",
        }

    def _convert_to_anthropic_messages(
        self, messages: list[dict[str, Any]]
    ) -> tuple[str | None, list[dict[str, Any]]]:
        """Split system prompt from messages and convert to Anthropic format."""
        system_prompt: str | None = None
        converted: list[dict[str, Any]] = []

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            if role == "system":
                if isinstance(content, str):
                    system_prompt = content
                elif isinstance(content, list):
                    system_prompt = " ".join(
                        p.get("text", "") for p in content if p.get("type") == "text"
                    )
                continue

            if isinstance(content, str):
                converted.append({"role": role, "content": content})
            elif isinstance(content, list):
                anthropic_content = []
                for part in content:
                    if part.get("type") == "text":
                        anthropic_content.append({"type": "text", "text": part.get("text", "")})
                    elif part.get("type") == "image_url":
                        url = part.get("image_url", {}).get("url", "")
                        if url.startswith("data:"):
                            media_type, data = url.split(";base64,", 1)
                            media_type = media_type.split(":", 1)[1]
                            anthropic_content.append({
                                "type": "image",
                                "source": {"type": "base64", "media_type": media_type, "data": data},
                            })
                converted.append({"role": role, "content": anthropic_content})

        return system_prompt, converted

    async def chat_completions(
        self,
        messages: list[dict[str, Any]],
        model: str,
        stream: bool = False,
        **kwargs: Any,
    ) -> ProviderResponse | AsyncGenerator[str, None]:
        if not self.is_available():
            raise AuthError("Anthropic API key not configured.")

        if "/" in model:
            model = model.split("/", 1)[1]

        system_prompt, converted_messages = self._convert_to_anthropic_messages(messages)

        payload: dict[str, Any] = {
            "model": model,
            "messages": converted_messages,
            "max_tokens": kwargs.get("max_tokens") or 4096,
            "stream": stream,
        }
        if system_prompt:
            payload["system"] = system_prompt
        if kwargs.get("temperature") is not None:
            payload["temperature"] = kwargs["temperature"]
        if kwargs.get("top_p") is not None:
            payload["top_p"] = kwargs["top_p"]
        if kwargs.get("stop") is not None:
            payload["stop_sequences"] = (
                kwargs["stop"] if isinstance(kwargs["stop"], list) else [kwargs["stop"]]
            )

        url = f"{self.base_url}/v1/messages"
        client = await self._get_client()

        if stream:
            return self._stream(client, url, payload)

        try:
            response = await client.post(url, headers=self._headers(), json=payload)
        except httpx.ConnectError as exc:
            raise ConnectionError.from_exception(exc, "Anthropic") from exc
        except httpx.TimeoutException as exc:
            raise TimeoutError("Anthropic request", 120_000) from exc

        if response.status_code in (401, 403):
            raise AuthError(f"Anthropic auth error: {response.text}")
        if response.status_code == 429:
            raise RateLimitError(int(response.headers.get("retry-after", 60)))
        if response.status_code >= 400:
            raise UpstreamError("Anthropic", response.text, response.status_code)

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
                raise AuthError(f"Anthropic auth error: {resp.status_code}")
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.strip():
                    continue
                if line.startswith("data: "):
                    data_str = line[6:]
                    if data_str == "[DONE]":
                        yield f"data: [DONE]\n"
                        break
                    yield f"{line}\n"

    def _parse_response(self, data: dict[str, Any], model: str) -> ProviderResponse:
        content_blocks = data.get("content", [])
        text = "".join(
            block.get("text", "") for block in content_blocks if block.get("type") == "text"
        )
        stop_reason = data.get("stop_reason", "end_turn") or "end_turn"
        usage_raw = data.get("usage", {})
        usage = TokenUsage(
            prompt_tokens=usage_raw.get("input_tokens", 0),
            completion_tokens=usage_raw.get("output_tokens", 0),
            total_tokens=usage_raw.get("input_tokens", 0) + usage_raw.get("output_tokens", 0),
        )
        return ProviderResponse(
            text=text,
            model_ref=ModelRef(provider_id=self.provider_id, model_id=model),
            usage=usage,
            raw=data,
            finish_reason=stop_reason,
        )

    async def list_models(self) -> list[dict[str, Any]]:
        if not self.is_available():
            return []
        client = await self._get_client()
        try:
            response = await client.get(
                f"{self.base_url}/v1/models",
                headers=self._headers(),
            )
            response.raise_for_status()
            return response.json().get("data", [])
        except Exception:
            return []

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
