"""OpenCode / NoAICode provider (session-based SDK proxy)."""
from __future__ import annotations

import time
from typing import Any, AsyncGenerator

import httpx

from ..domain.enums import AuthMethod, ProviderType
from ..domain.exceptions import (
    AuthError,
    ConnectionError,
    EmptyResponseError,
    RateLimitError,
    TimeoutError,
    UpstreamError,
)
from ..domain.value_objects import ModelRef, ProviderCredential, TokenUsage
from .base import BaseProvider, ProviderResponse


class OpenCodeProvider(BaseProvider):
    """
    Provider that proxies requests through the OpenCode/NoAICode serve instance.
    Uses the session-based SDK (not direct OpenAI-compatible API).
    """

    provider_type = ProviderType.OPENCODE
    auth_method = AuthMethod.NO_AUTH
    default_base_url = "http://localhost:7012"

    def __init__(self, credential: ProviderCredential) -> None:
        super().__init__(credential)
        self._client: httpx.AsyncClient | None = None
        self._timeout = httpx.Timeout(120.0, connect=10.0)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self._timeout,
            )
        return self._client

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        client = await self._get_client()
        try:
            response = await client.request(method, path, **kwargs)
        except httpx.ConnectError as exc:
            raise ConnectionError.from_exception(exc, "OpenCode") from exc
        except httpx.TimeoutException as exc:
            raise TimeoutError("OpenCode request", 120_000) from exc

        if response.status_code == 401 or response.status_code == 403:
            raise AuthError(f"OpenCode auth error: {response.text}")
        if response.status_code == 429:
            retry_after = int(response.headers.get("retry-after", 60))
            raise RateLimitError(retry_after)
        if response.status_code >= 400:
            raise UpstreamError("OpenCode", response.text, response.status_code)

        return response.json()

    async def get_config(self) -> dict[str, Any]:
        return await self._request("GET", "/config")

    async def get_providers(self) -> list[dict[str, Any]]:
        data = await self._request("GET", "/config/providers")
        if isinstance(data, list):
            return data
        return data.get("providers", [])

    async def create_session(self, title: str = "New Session") -> dict[str, Any]:
        return await self._request("POST", "/session", json={"title": title})

    async def get_session(self, session_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/session/{session_id}")

    async def delete_session(self, session_id: str) -> dict[str, Any]:
        return await self._request("DELETE", f"/session/{session_id}")

    async def abort_session(self, session_id: str) -> dict[str, Any]:
        return await self._request("POST", f"/session/{session_id}/abort")

    async def get_session_messages(self, session_id: str) -> list[dict[str, Any]]:
        data = await self._request("GET", f"/session/{session_id}/message")
        if isinstance(data, list):
            return data
        return data.get("messages", [])

    async def prompt(
        self,
        session_id: str,
        message: str,
        no_reply: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "parts": [{"type": "text", "text": message}],
            "noReply": no_reply,
        }
        result = await self._request("POST", f"/session/{session_id}/message", json=payload)
        self._check_auth_in_response(result)
        return result

    def _check_auth_in_response(self, response: dict[str, Any]) -> None:
        error_msg = (
            response.get("info", {})
            .get("error", {})
            .get("data", {})
            .get("message", "")
            .lower()
        )
        if any(k in error_msg for k in ("401", "token", "auth")):
            raise AuthError("Token authentication failed in OpenCode response")

    def extract_text(self, response: dict[str, Any]) -> str:
        """Extract text from various OpenCode response structures."""
        if not response:
            return ""

        # Direct parts array
        parts = response.get("parts", [])
        if parts:
            text = "".join(p.get("text", "") for p in parts if p.get("type") == "text")
            if text:
                return text

        # Nested in info.assistant.parts
        assistant_parts = response.get("info", {}).get("assistant", {}).get("parts", [])
        if assistant_parts:
            text = "".join(p.get("text", "") for p in assistant_parts if p.get("type") == "text")
            if text:
                return text

        # Direct text field
        if isinstance(response.get("text"), str):
            return response["text"]

        # Message content
        if response.get("message", {}).get("content"):
            return response["message"]["content"]

        # Content field
        if isinstance(response.get("content"), str):
            return response["content"]

        # Data wrapper
        if response.get("data"):
            return self.extract_text(response["data"])

        return ""

    async def chat_completions(
        self,
        messages: list[dict[str, Any]],
        model: str,
        stream: bool = False,
        **kwargs: Any,
    ) -> ProviderResponse | AsyncGenerator[str, None]:
        raise NotImplementedError(
            "OpenCodeProvider uses session-based prompting, not direct chat completions. "
            "Use the AIService which manages sessions."
        )

    async def list_models(self) -> list[dict[str, Any]]:
        providers = await self.get_providers()
        models = []
        for provider in providers:
            for model_id, model_data in (provider.get("models") or {}).items():
                models.append({
                    "id": f"{provider['id']}/{model_id}",
                    "provider_id": provider["id"],
                    "model_id": model_id,
                    "name": model_data.get("name", model_id),
                    "status": model_data.get("status", "active"),
                })
        return models

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
