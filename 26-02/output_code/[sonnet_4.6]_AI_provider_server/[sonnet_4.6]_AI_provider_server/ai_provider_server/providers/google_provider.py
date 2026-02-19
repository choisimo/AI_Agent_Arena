"""Google Gemini provider."""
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


class GoogleProvider(BaseProvider):
    """
    Google Gemini provider.
    Auth: API key (query param or header).
    Topology note: Uses generativelanguage.googleapis.com — distinct endpoint.
    """

    provider_type = ProviderType.GOOGLE
    auth_method = AuthMethod.API_KEY
    default_base_url = "https://generativelanguage.googleapis.com/v1beta"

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

    def _convert_to_gemini_messages(
        self, messages: list[dict[str, Any]]
    ) -> tuple[str | None, list[dict[str, Any]]]:
        system_prompt: str | None = None
        contents: list[dict[str, Any]] = []

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            if role == "system":
                system_prompt = content if isinstance(content, str) else str(content)
                continue

            gemini_role = "model" if role == "assistant" else "user"
            if isinstance(content, str):
                contents.append({"role": gemini_role, "parts": [{"text": content}]})
            elif isinstance(content, list):
                parts = []
                for part in content:
                    if part.get("type") == "text":
                        parts.append({"text": part.get("text", "")})
                if parts:
                    contents.append({"role": gemini_role, "parts": parts})

        return system_prompt, contents

    async def chat_completions(
        self,
        messages: list[dict[str, Any]],
        model: str,
        stream: bool = False,
        **kwargs: Any,
    ) -> ProviderResponse | AsyncGenerator[str, None]:
        if not self.is_available():
            raise AuthError("Google API key not configured.")

        if "/" in model:
            model = model.split("/", 1)[1]

        system_prompt, contents = self._convert_to_gemini_messages(messages)

        payload: dict[str, Any] = {"contents": contents}
        if system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}

        generation_config: dict[str, Any] = {}
        if kwargs.get("temperature") is not None:
            generation_config["temperature"] = kwargs["temperature"]
        if kwargs.get("max_tokens") is not None:
            generation_config["maxOutputTokens"] = kwargs["max_tokens"]
        if kwargs.get("top_p") is not None:
            generation_config["topP"] = kwargs["top_p"]
        if generation_config:
            payload["generationConfig"] = generation_config

        action = "streamGenerateContent" if stream else "generateContent"
        url = f"{self.base_url}/models/{model}:{action}"
        params = {"key": self.credential.api_key}
        if stream:
            params["alt"] = "sse"

        client = await self._get_client()

        if stream:
            return self._stream(client, url, payload, params)

        try:
            response = await client.post(
                url,
                headers={"Content-Type": "application/json"},
                json=payload,
                params=params,
            )
        except httpx.ConnectError as exc:
            raise ConnectionError.from_exception(exc, "Google") from exc
        except httpx.TimeoutException as exc:
            raise TimeoutError("Google request", 120_000) from exc

        if response.status_code in (401, 403):
            raise AuthError(f"Google auth error: {response.text}")
        if response.status_code == 429:
            raise RateLimitError(int(response.headers.get("retry-after", 60)))
        if response.status_code >= 400:
            raise UpstreamError("Google", response.text, response.status_code)

        data = response.json()
        return self._parse_response(data, model)

    async def _stream(
        self,
        client: httpx.AsyncClient,
        url: str,
        payload: dict[str, Any],
        params: dict[str, Any],
    ) -> AsyncGenerator[str, None]:
        async with client.stream(
            "POST",
            url,
            headers={"Content-Type": "application/json"},
            json=payload,
            params=params,
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.strip():
                    continue
                if line.startswith("data: "):
                    yield f"{line}\n"

    def _parse_response(self, data: dict[str, Any], model: str) -> ProviderResponse:
        candidates = data.get("candidates", [{}])
        candidate = candidates[0] if candidates else {}
        parts = candidate.get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if "text" in p)
        finish_reason = candidate.get("finishReason", "STOP")

        usage_meta = data.get("usageMetadata", {})
        usage = TokenUsage(
            prompt_tokens=usage_meta.get("promptTokenCount", 0),
            completion_tokens=usage_meta.get("candidatesTokenCount", 0),
            total_tokens=usage_meta.get("totalTokenCount", 0),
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
            response = await client.get(
                f"{self.base_url}/models",
                params={"key": self.credential.api_key},
            )
            response.raise_for_status()
            return response.json().get("models", [])
        except Exception:
            return []

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
