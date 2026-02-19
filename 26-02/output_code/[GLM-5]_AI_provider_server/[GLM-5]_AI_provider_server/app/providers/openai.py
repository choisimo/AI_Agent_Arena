"""OpenAI provider implementation."""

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
    ProviderError,
    StreamChunk,
)


class OpenAIProvider(BaseProvider):
    """OpenAI provider implementation."""

    provider_id = "openai"
    provider_name = "OpenAI"
    auth_type = AuthType.API_KEY

    # Known OpenAI models with their specs
    KNOWN_MODELS: dict[str, dict[str, Any]] = {
        "gpt-4o": {"context": 128000, "output": 16384, "vision": True, "tools": True},
        "gpt-4o-mini": {"context": 128000, "output": 16384, "vision": True, "tools": True},
        "gpt-4-turbo": {"context": 128000, "output": 4096, "vision": True, "tools": True},
        "gpt-4": {"context": 8192, "output": 4096, "vision": False, "tools": True},
        "gpt-3.5-turbo": {"context": 16384, "output": 4096, "vision": False, "tools": True},
        "o1-preview": {"context": 128000, "output": 32768, "vision": True, "tools": False},
        "o1-mini": {"context": 128000, "output": 65536, "vision": False, "tools": False},
    }

    def __init__(self, config: ProviderConfig | None = None) -> None:
        settings = get_settings()
        config = config or ProviderConfig(
            base_url=settings.provider.openai_base_url,
            api_key=settings.provider.openai_api_key,
            auth_type=AuthType.API_KEY,
        )
        super().__init__(config)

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
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return headers

    async def chat(self, request: ChatRequest) -> ChatResponse:
        """Send chat completion request."""
        if not self._client:
            await self.initialize()

        model_id = self._parse_model_id(request.model)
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
        import json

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
        """Get available models."""
        models = []

        for model_id, specs in self.KNOWN_MODELS.items():
            models.append(ProviderModel(
                id=model_id,
                name=f"OpenAI {model_id}",
                provider_id=self.provider_id,
                cost=Cost(input_per_token=0.01, output_per_token=0.03),  # Placeholder
                context_window=ContextWindow(
                    max_input_tokens=specs["context"],
                    max_output_tokens=specs["output"],
                ),
                capabilities=Capabilities(
                    supports_text=True,
                    supports_vision=specs.get("vision", False),
                    supports_tool_call=specs.get("tools", False),
                    supports_streaming=True,
                ),
                status="active",
            ))

        return models

    def _build_payload(self, request: ChatRequest, model_id: str) -> dict[str, Any]:
        """Build request payload."""
        payload: dict[str, Any] = {
            "model": model_id,
            "messages": request.messages,
        }

        if request.temperature is not None:
            payload["temperature"] = request.temperature
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens
        if request.top_p is not None:
            payload["top_p"] = request.top_p
        if request.stop is not None:
            payload["stop"] = request.stop
        if request.tools is not None:
            payload["tools"] = request.tools
        if request.tool_choice is not None:
            payload["tool_choice"] = request.tool_choice
        if request.stream:
            payload["stream"] = True

        return payload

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
            tool_calls=message.get("tool_calls"),
            raw_response=data,
        )

    async def validate_auth(self) -> bool:
        """Validate authentication."""
        if not self.config.api_key:
            return False
        try:
            if not self._client:
                await self.initialize()
            response = await self._client.get(f"{self.config.base_url}/models")
            return response.status_code == 200
        except Exception:
            return False
