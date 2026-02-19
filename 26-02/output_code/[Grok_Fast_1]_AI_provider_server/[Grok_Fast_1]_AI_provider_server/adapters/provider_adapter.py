"""
Provider adapters for AI services.
Abstract base adapter with specific implementations for different providers.
"""

import asyncio
import time
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, AsyncGenerator
from datetime import datetime

import httpx
from pydantic import BaseModel

from domain.models import Provider, Model, ChatRequest, ChatResponse, Message
from config.settings import get_settings


class ProviderError(Exception):
    """Base exception for provider errors."""
    pass


class AuthenticationError(ProviderError):
    """Authentication failed."""
    pass


class RateLimitError(ProviderError):
    """Rate limit exceeded."""
    pass


class ModelNotFoundError(ProviderError):
    """Requested model not found."""
    pass


class ProviderAdapter(ABC):
    """Abstract base class for AI provider adapters."""

    def __init__(self, provider: Provider):
        self.provider = provider
        self.client = httpx.AsyncClient(
            timeout=provider.timeout,
            base_url=provider.base_url,
        )
        self._models_cache: Optional[List[Model]] = None
        self._models_cache_time: Optional[float] = None
        self._cache_ttl = 3600  # 1 hour

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.client.aclose()

    @abstractmethod
    async def authenticate(self) -> bool:
        """Authenticate with the provider."""
        pass

    @abstractmethod
    async def list_models(self) -> List[Model]:
        """List available models from the provider."""
        pass

    @abstractmethod
    async def chat_completion(
        self,
        request: ChatRequest,
        model: str,
    ) -> ChatResponse:
        """Perform chat completion."""
        pass

    @abstractmethod
    async def stream_chat_completion(
        self,
        request: ChatRequest,
        model: str,
    ) -> AsyncGenerator[ChatResponse, None]:
        """Stream chat completion responses."""
        pass

    async def get_models_cached(self) -> List[Model]:
        """Get models with caching."""
        now = time.time()
        if (
            self._models_cache is None or
            self._models_cache_time is None or
            now - self._models_cache_time > self._cache_ttl
        ):
            self._models_cache = await self.list_models()
            self._models_cache_time = now
        return self._models_cache

    def get_model(self, model_id: str) -> Optional[Model]:
        """Get a specific model by ID."""
        models = self._models_cache or []
        return next((m for m in models if m.id == model_id), None)

    async def health_check(self) -> bool:
        """Check if provider is healthy."""
        try:
            models = await self.list_models()
            return len(models) > 0
        except Exception:
            return False


class OpenAIAdapter(ProviderAdapter):
    """Adapter for OpenAI API."""

    async def authenticate(self) -> bool:
        """Authenticate using API key."""
        if not self.provider.api_key:
            return False

        self.client.headers.update({
            "Authorization": f"Bearer {self.provider.api_key}",
            "Content-Type": "application/json",
        })
        return True

    async def list_models(self) -> List[Model]:
        """List OpenAI models."""
        response = await self.client.get("/v1/models")
        response.raise_for_status()
        data = response.json()

        models = []
        for model_data in data.get("data", []):
            model = Model(
                id=model_data["id"],
                name=model_data.get("id"),  # OpenAI uses ID as name
                provider=self.provider.id,
                status="available",
                metadata=model_data,
                last_updated=datetime.fromtimestamp(model_data.get("created", 0)),
            )
            models.append(model)

        return models

    async def chat_completion(
        self,
        request: ChatRequest,
        model: str,
    ) -> ChatResponse:
        """OpenAI chat completion."""
        payload = {
            "model": model,
            "messages": request.messages,
            "temperature": request.temperature,
            "stream": False,
        }
        if request.max_tokens:
            payload["max_tokens"] = request.max_tokens

        response = await self.client.post("/v1/chat/completions", json=payload)
        response.raise_for_status()
        data = response.json()

        choice = data["choices"][0]
        message = Message(
            id=choice["message"]["role"] + "_" + str(int(time.time())),
            role=choice["message"]["role"],
            content=choice["message"]["content"],
        )

        return ChatResponse(
            message=message,
            model=data["model"],
            provider=self.provider.id,
            usage=data.get("usage"),
        )

    async def stream_chat_completion(
        self,
        request: ChatRequest,
        model: str,
    ) -> AsyncGenerator[ChatResponse, None]:
        """Stream OpenAI chat completion."""
        payload = {
            "model": model,
            "messages": request.messages,
            "temperature": request.temperature,
            "stream": True,
        }
        if request.max_tokens:
            payload["max_tokens"] = request.max_tokens

        async with self.client.stream("POST", "/v1/chat/completions", json=payload) as response:
            response.raise_for_status()

            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data_str = line[6:]
                    if data_str == "[DONE]":
                        break

                    try:
                        data = httpx.json.loads(data_str)
                        if "choices" in data and data["choices"]:
                            choice = data["choices"][0]
                            if "delta" in choice and "content" in choice["delta"]:
                                message = Message(
                                    id=f"chunk_{int(time.time())}",
                                    role="assistant",
                                    content=choice["delta"]["content"],
                                )
                                yield ChatResponse(
                                    message=message,
                                    model=data.get("model", model),
                                    provider=self.provider.id,
                                )
                    except Exception:
                        continue


class GitHubCopilotAdapter(ProviderAdapter):
    """Adapter for GitHub Copilot."""

    async def authenticate(self) -> bool:
        """Authenticate using device code or API key."""
        if self.provider.auth_type == "device_code" and self.provider.device_code:
            # GitHub Copilot device flow authentication
            self.client.headers.update({
                "Authorization": f"token {self.provider.device_code}",
                "Content-Type": "application/json",
            })
            return True
        elif self.provider.api_key:
            # Alternative authentication
            self.client.headers.update({
                "Authorization": f"Bearer {self.provider.api_key}",
                "Content-Type": "application/json",
            })
            return True
        return False

    async def list_models(self) -> List[Model]:
        """List GitHub Copilot models."""
        # GitHub Copilot has specific models
        return [
            Model(
                id="gpt-4o",
                name="GPT-4o GitHub Copilot",
                provider=self.provider.id,
                status="available",
                context_window=128000,
                capabilities=["streaming", "function_calling"],
            ),
            Model(
                id="gpt-4.1",
                name="GPT-4.1 GitHub Copilot",
                provider=self.provider.id,
                status="available",
                context_window=128000,
                capabilities=["streaming", "function_calling"],
            ),
            Model(
                id="gpt-5-mini",
                name="GPT-5 Mini GitHub Copilot",
                provider=self.provider.id,
                status="available",
                context_window=128000,
                capabilities=["streaming"],
            ),
        ]

    async def chat_completion(
        self,
        request: ChatRequest,
        model: str,
    ) -> ChatResponse:
        """GitHub Copilot chat completion."""
        # Similar to OpenAI but with GitHub-specific endpoint
        payload = {
            "model": model,
            "messages": request.messages,
            "temperature": request.temperature,
            "stream": False,
        }
        if request.max_tokens:
            payload["max_tokens"] = request.max_tokens

        response = await self.client.post("/v1/chat/completions", json=payload)
        response.raise_for_status()
        data = response.json()

        choice = data["choices"][0]
        message = Message(
            id=choice["message"]["role"] + "_" + str(int(time.time())),
            role=choice["message"]["role"],
            content=choice["message"]["content"],
        )

        return ChatResponse(
            message=message,
            model=data["model"],
            provider=self.provider.id,
            usage=data.get("usage"),
        )

    async def stream_chat_completion(
        self,
        request: ChatRequest,
        model: str,
    ) -> AsyncGenerator[ChatResponse, None]:
        """Stream GitHub Copilot chat completion."""
        payload = {
            "model": model,
            "messages": request.messages,
            "temperature": request.temperature,
            "stream": True,
        }
        if request.max_tokens:
            payload["max_tokens"] = request.max_tokens

        async with self.client.stream("POST", "/v1/chat/completions", json=payload) as response:
            response.raise_for_status()

            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data_str = line[6:]
                    if data_str == "[DONE]":
                        break

                    try:
                        data = httpx.json.loads(data_str)
                        if "choices" in data and data["choices"]:
                            choice = data["choices"][0]
                            if "delta" in choice and "content" in choice["delta"]:
                                message = Message(
                                    id=f"chunk_{int(time.time())}",
                                    role="assistant",
                                    content=choice["delta"]["content"],
                                )
                                yield ChatResponse(
                                    message=message,
                                    model=data.get("model", model),
                                    provider=self.provider.id,
                                )
                    except Exception:
                        continue


class AnthropicAdapter(ProviderAdapter):
    """Adapter for Anthropic Claude."""

    async def authenticate(self) -> bool:
        """Authenticate using API key."""
        if not self.provider.api_key:
            return False

        self.client.headers.update({
            "x-api-key": self.provider.api_key,
            "Content-Type": "application/json",
        })
        return True

    async def list_models(self) -> List[Model]:
        """List Anthropic models."""
        # Anthropic models are well-known
        return [
            Model(
                id="claude-3-opus",
                name="Claude 3 Opus",
                provider=self.provider.id,
                status="available",
                context_window=200000,
                capabilities=["streaming"],
            ),
            Model(
                id="claude-3-sonnet",
                name="Claude 3 Sonnet",
                provider=self.provider.id,
                status="available",
                context_window=200000,
                capabilities=["streaming"],
            ),
            Model(
                id="claude-3-haiku",
                name="Claude 3 Haiku",
                provider=self.provider.id,
                status="available",
                context_window=200000,
                capabilities=["streaming"],
            ),
        ]

    async def chat_completion(
        self,
        request: ChatRequest,
        model: str,
    ) -> ChatResponse:
        """Anthropic chat completion."""
        # Convert OpenAI format to Anthropic format
        system_message = None
        messages = []
        for msg in request.messages:
            if msg["role"] == "system":
                system_message = msg["content"]
            else:
                messages.append(msg)

        payload = {
            "model": model,
            "messages": messages,
            "temperature": request.temperature,
            "stream": False,
        }
        if system_message:
            payload["system"] = system_message
        if request.max_tokens:
            payload["max_tokens"] = request.max_tokens

        response = await self.client.post("/v1/messages", json=payload)
        response.raise_for_status()
        data = response.json()

        message = Message(
            id=f"anthropic_{int(time.time())}",
            role="assistant",
            content=data["content"][0]["text"],
        )

        return ChatResponse(
            message=message,
            model=data["model"],
            provider=self.provider.id,
            usage=data.get("usage"),
        )

    async def stream_chat_completion(
        self,
        request: ChatRequest,
        model: str,
    ) -> AsyncGenerator[ChatResponse, None]:
        """Stream Anthropic chat completion."""
        system_message = None
        messages = []
        for msg in request.messages:
            if msg["role"] == "system":
                system_message = msg["content"]
            else:
                messages.append(msg)

        payload = {
            "model": model,
            "messages": messages,
            "temperature": request.temperature,
            "stream": True,
        }
        if system_message:
            payload["system"] = system_message
        if request.max_tokens:
            payload["max_tokens"] = request.max_tokens

        async with self.client.stream("POST", "/v1/messages", json=payload) as response:
            response.raise_for_status()

            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data_str = line[6:]
                    if data_str == "[DONE]":
                        break

                    try:
                        data = httpx.json.loads(data_str)
                        if data.get("type") == "content_block_delta":
                            content = data["delta"]["text"]
                            message = Message(
                                id=f"chunk_{int(time.time())}",
                                role="assistant",
                                content=content,
                            )
                            yield ChatResponse(
                                message=message,
                                model=model,
                                provider=self.provider.id,
                            )
                    except Exception:
                        continue


def create_adapter(provider: Provider) -> ProviderAdapter:
    """Factory function to create provider adapter."""
    if provider.type == "openai":
        return OpenAIAdapter(provider)
    elif provider.type == "github_copilot":
        return GitHubCopilotAdapter(provider)
    elif provider.type == "anthropic":
        return AnthropicAdapter(provider)
    else:
        raise ValueError(f"Unsupported provider type: {provider.type}")
