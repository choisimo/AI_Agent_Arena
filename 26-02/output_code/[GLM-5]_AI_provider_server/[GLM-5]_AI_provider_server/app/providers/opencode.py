"""OpenCode Zen provider for free models."""

import json
from collections.abc import AsyncGenerator
from typing import Any

import httpx

from app.config.settings import get_settings
from app.domain.base import AuthType, Capabilities, ContextWindow, Cost
from app.domain.provider import ProviderConfig, ProviderModel
from app.providers.base import (
    AuthError,
    BaseProvider,
    ChatRequest,
    ChatResponse,
    ModelNotFoundError,
    ProviderError,
    StreamChunk,
)


class OpenCodeProvider(BaseProvider):
    """OpenCode Zen provider implementation."""

    provider_id = "opencode"
    provider_name = "OpenCode Zen"
    auth_type = AuthType.API_KEY

    def __init__(self, config: ProviderConfig | None = None) -> None:
        settings = get_settings()
        config = config or ProviderConfig(
            base_url=settings.provider.opencode_base_url,
            api_key=settings.provider.opencode_api_key,
            auth_type=AuthType.API_KEY,
        )
        super().__init__(config)
        self._models_cache: dict[str, ProviderModel] = {}

    async def initialize(self) -> None:
        """Initialize HTTP client."""
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.config.timeout, connect=self.config.connect_timeout),
            headers=self._build_headers(),
        )

    async def close(self) -> None:
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

    def _build_headers(self) -> dict[str, str]:
        """Build HTTP headers."""
        return {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def chat(self, request: ChatRequest) -> ChatResponse:
        """Send chat completion request."""
        if not self._client:
            await self.initialize()

        model_id = self._parse_model_id(request.model)
        model = self._models_cache.get(model_id)

        if not model:
            raise ModelNotFoundError(self.provider_id, model_id)

        if not model.is_free:
            raise ProviderError(
                self.provider_id,
                f"Model '{model_id}' is not free. API key required.",
                400,
            )

        payload = self._build_payload(request, model_id)

        response = await self._client.post(
            f"{self.config.base_url}/chat/completions",
            json=payload,
        )

        if response.status_code == 401:
            raise AuthError(self.provider_id)
        if response.status_code == 429:
            raise ProviderError(self.provider_id, "Rate limit exceeded", 429)
        if response.status_code >= 400:
            raise ProviderError(self.provider_id, response.text, response.status_code)

        data = response.json()
        return self._parse_response(data, model_id)

    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[StreamChunk, None]:
        """Send streaming chat completion request."""
        if not self._client:
            await self.initialize()

        model_id = self._parse_model_id(request.model)
        payload = self._build_payload(request, model_id)
        payload["stream"] = True

        async with self._client.stream(
            "POST",
            f"{self.config.base_url}/chat/completions",
            json=payload,
            headers={**self._build_headers(), "Accept": "text/event-stream"},
        ) as response:
            response.raise_for_status()

            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                if line.startswith("data: "):
                    data = line[6:]
                    if data == "[DONE]":
                        break
                    try:
                        chunk_data = json.loads(data)
                        delta = chunk_data.get("choices", [{}])[0].get("delta", {}).get("content", "")
                        finish_reason = chunk_data.get("choices", [{}])[0].get("finish_reason")
                        if delta or finish_reason:
                            yield StreamChunk(
                                id=chunk_data.get("id", ""),
                                model=model_id,
                                provider=self.provider_id,
                                delta=delta,
                                finish_reason=finish_reason,
                            )
                    except json.JSONDecodeError:
                        continue

    async def get_models(self) -> list[ProviderModel]:
        """Get available models from models.dev."""
        settings = get_settings()

        async with httpx.AsyncClient() as client:
            response = await client.get(settings.model_registry.models_dev_url)
            response.raise_for_status()
            data = response.json()

        models = []
        opencode_data = data.get("opencode", {})
        provider_models = opencode_data.get("models", {})

        for model_id, model_data in provider_models.items():
            if not isinstance(model_data, dict):
                continue

            model = self._parse_model(model_id, model_data)
            models.append(model)
            self._models_cache[model_id] = model

        return models

    def _parse_model(self, model_id: str, data: dict[str, Any]) -> ProviderModel:
        """Parse model from API data."""
        cost_data = data.get("cost", {})
        input_cost = cost_data.get("input", 0) or 0
        output_cost = cost_data.get("output", 0) or 0

        limit_data = data.get("limit", {})
        modalities = data.get("modalities", {})

        return ProviderModel(
            id=model_id,
            name=data.get("name", model_id),
            provider_id=self.provider_id,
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

    def _build_payload(self, request: ChatRequest, model_id: str) -> dict[str, Any]:
        """Build request payload."""
        messages = self._convert_messages(request.messages)

        payload: dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "stream": False,
        }

        if request.temperature is not None:
            payload["temperature"] = request.temperature
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens
        if request.top_p is not None:
            payload["top_p"] = request.top_p
        if request.stop is not None:
            payload["stop"] = request.stop

        return payload

    def _convert_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Convert messages to provider format."""
        converted = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            if isinstance(content, str):
                if content:
                    converted.append({"role": role, "content": content})
            elif isinstance(content, list):
                text_parts = []
                for part in content:
                    if part.get("type") == "text":
                        text_parts.append(part.get("text", ""))
                if text_parts:
                    converted.append({"role": role, "content": "\n".join(text_parts)})

        return converted

    def _parse_response(self, data: dict[str, Any], model_id: str) -> ChatResponse:
        """Parse API response."""
        choice = data.get("choices", [{}])[0]
        message = choice.get("message", {})

        return ChatResponse(
            id=data.get("id", ""),
            model=model_id,
            provider=self.provider_id,
            content=message.get("content", ""),
            finish_reason=choice.get("finish_reason", "stop"),
            usage=data.get("usage", {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}),
            raw_response=data,
        )

    async def validate_auth(self) -> bool:
        """Validate authentication."""
        try:
            await self.get_models()
            return True
        except Exception:
            return False
