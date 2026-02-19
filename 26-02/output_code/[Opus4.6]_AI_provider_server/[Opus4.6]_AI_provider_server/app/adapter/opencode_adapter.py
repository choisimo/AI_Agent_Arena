from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from typing import Any

import httpx

from app.adapter.base import BaseProviderAdapter
from app.adapter.http_client import get_http_client_manager
from app.config import get_settings
from app.domain.exceptions import (
    AuthenticationError,
    ConnectionError as ProviderConnectionError,
    EmptyResponseError,
    RateLimitError,
    TimeoutError as ProviderTimeoutError,
    UpstreamError,
)

logger = logging.getLogger(__name__)


class OpenCodeAdapter(BaseProviderAdapter):
    """Adapter for OpenCode/NoAICode Serve instance.

    Communicates with the opencode-ai serve process via its HTTP API.
    Handles session management, prompt sending, and response extraction.
    """

    @property
    def provider_id(self) -> str:
        return "opencode"

    def _get_client(self) -> httpx.AsyncClient:
        settings = get_settings()
        return get_http_client_manager().get_client(
            "opencode",
            timeout=float(settings.opencode.timeout),
            connect_timeout=float(settings.opencode.connect_timeout),
        )

    @property
    def _base_url(self) -> str:
        return get_settings().opencode.base_url

    # ---- Session Management ----

    async def create_session(self, title: str = "New Session") -> dict[str, Any]:
        return await self._request("POST", "/session", json={"title": title})

    async def get_session(self, session_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/session/{session_id}")

    async def list_sessions(self) -> list[dict[str, Any]]:
        result = await self._request("GET", "/session")
        return result if isinstance(result, list) else result.get("sessions", [])

    async def delete_session(self, session_id: str) -> dict[str, Any]:
        return await self._request("DELETE", f"/session/{session_id}")

    async def abort_session(self, session_id: str) -> dict[str, Any]:
        return await self._request("POST", f"/session/{session_id}/abort")

    async def get_session_messages(self, session_id: str) -> list[dict[str, Any]]:
        result = await self._request("GET", f"/session/{session_id}/messages")
        return result if isinstance(result, list) else result.get("messages", [])

    # ---- Prompt ----

    async def prompt(
        self,
        session_id: str,
        message: str,
        no_reply: bool = False,
    ) -> dict[str, Any]:
        logger.debug("prompt() session=%s no_reply=%s", session_id, no_reply)
        result = await self._request(
            "POST",
            f"/session/{session_id}/prompt",
            json={
                "parts": [{"type": "text", "text": message}],
                "noReply": no_reply,
            },
        )
        self._check_auth_error_in_response(result)
        return result

    # ---- Config / Providers ----

    async def get_config(self) -> dict[str, Any]:
        return await self._request("GET", "/config")

    async def get_providers(self) -> list[dict[str, Any]]:
        result = await self._request("GET", "/config/providers")
        return result if isinstance(result, list) else result.get("providers", [])

    async def get_agents(self) -> list[dict[str, Any]]:
        result = await self._request("GET", "/app/agents")
        return result if isinstance(result, list) else result.get("agents", [])

    # ---- BaseProviderAdapter interface ----

    async def chat_completion(
        self,
        model: str,
        messages: list[dict[str, Any]],
        stream: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any] | AsyncGenerator[str, None]:
        raise NotImplementedError(
            "OpenCode adapter uses session-based prompt(), not direct chat_completion(). "
            "Use the AIService layer instead."
        )

    async def list_models(self) -> list[dict[str, Any]]:
        providers = await self.get_providers()
        models: list[dict[str, Any]] = []
        for provider in providers:
            if isinstance(provider, dict):
                for m in (provider.get("models") or {}).values():
                    if isinstance(m, dict):
                        models.append(m)
        return models

    async def health_check(self) -> dict[str, Any]:
        try:
            config = await self.get_config()
            return {"status": "ok", "connected": True, "config": config}
        except Exception as e:
            return {"status": "error", "connected": False, "error": str(e)}

    async def close(self) -> None:
        await get_http_client_manager().close_client("opencode")

    def can_retry_error(self, error: Exception) -> bool:
        return AuthenticationError.is_auth_error(error)

    # ---- Internal ----

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        client = self._get_client()
        url = f"{self._base_url}{path}"
        try:
            response = await client.request(method, url, **kwargs)
            return self._unwrap_response(response)
        except httpx.ConnectError as e:
            raise ProviderConnectionError("OpenCode", str(e))
        except httpx.TimeoutException as e:
            raise ProviderTimeoutError("OpenCode request", 30000)

    def _unwrap_response(self, response: httpx.Response) -> Any:
        if response.status_code == 429:
            retry_after = int(response.headers.get("retry-after", "60"))
            raise RateLimitError(retry_after)

        if response.status_code in (401, 403):
            raise AuthenticationError(f"OpenCode auth error: {response.text}")

        if response.status_code >= 400:
            raise UpstreamError("OpenCode", response.text, response.status_code)

        data = response.json()
        # Unwrap SDK envelope: { data: ..., error: ... }
        if isinstance(data, dict):
            if "error" in data and data["error"]:
                error_msg = data["error"].get("message", str(data["error"])) if isinstance(data["error"], dict) else str(data["error"])
                raise UpstreamError("OpenCode", error_msg)
            if "data" in data:
                return data["data"]
        return data

    def _check_auth_error_in_response(self, response: Any) -> None:
        if not isinstance(response, dict):
            return
        error_msg = ""
        info = response.get("info", {})
        if isinstance(info, dict):
            error_data = info.get("error", {})
            if isinstance(error_data, dict):
                error_msg = str(error_data.get("data", {}).get("message", "")).lower()
        if any(p in error_msg for p in ("401", "token", "auth")):
            raise AuthenticationError("Token authentication failed in response")


_adapter_instance: OpenCodeAdapter | None = None


def get_opencode_adapter() -> OpenCodeAdapter:
    global _adapter_instance
    if _adapter_instance is None:
        _adapter_instance = OpenCodeAdapter()
    return _adapter_instance
