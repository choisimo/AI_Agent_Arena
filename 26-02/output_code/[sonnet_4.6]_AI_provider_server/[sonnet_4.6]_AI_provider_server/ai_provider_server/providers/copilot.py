"""GitHub Copilot provider (Bearer token / device code flow)."""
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


class CopilotProvider(BaseProvider):
    """
    GitHub Copilot provider.
    Auth: Bearer token (from device code flow or pre-configured OAuth token).
    Topology note: Uses a distinct base URL from OpenAI to avoid conflicts.
    """

    provider_type = ProviderType.COPILOT
    auth_method = AuthMethod.BEARER_TOKEN
    default_base_url = "https://api.githubcopilot.com"

    DEVICE_CODE_URL = "https://github.com/login/device/code"
    TOKEN_URL = "https://github.com/login/oauth/access_token"
    CLIENT_ID = "Iv1.b507a08c87ecfe98"

    def __init__(self, credential: ProviderCredential) -> None:
        super().__init__(credential)
        self._client: httpx.AsyncClient | None = None

    def _validate_credential(self) -> None:
        pass

    def is_available(self) -> bool:
        return bool(self.credential.bearer_token)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(120.0, connect=10.0),
            )
        return self._client

    def _headers(self) -> dict[str, str]:
        token = self.credential.bearer_token or ""
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Editor-Version": "vscode/1.85.0",
            "Editor-Plugin-Version": "copilot/1.138.0",
            "User-Agent": "GithubCopilot/1.138.0",
        }

    async def chat_completions(
        self,
        messages: list[dict[str, Any]],
        model: str,
        stream: bool = False,
        **kwargs: Any,
    ) -> ProviderResponse | AsyncGenerator[str, None]:
        if not self.is_available():
            raise AuthError("GitHub Copilot token not configured. Run device code flow.")

        if "/" in model:
            model = model.split("/", 1)[1]

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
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
            raise ConnectionError.from_exception(exc, "Copilot") from exc
        except httpx.TimeoutException as exc:
            raise TimeoutError("Copilot request", 120_000) from exc

        if response.status_code in (401, 403):
            raise AuthError(f"Copilot auth error ({response.status_code}): {response.text}")
        if response.status_code == 429:
            raise RateLimitError(int(response.headers.get("retry-after", 60)))
        if response.status_code >= 400:
            raise UpstreamError("Copilot", response.text, response.status_code)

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
                raise AuthError(f"Copilot auth error: {resp.status_code}")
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
            response = await client.get(
                f"{self.base_url}/models",
                headers=self._headers(),
            )
            response.raise_for_status()
            data = response.json()
            return data.get("data", [])
        except Exception:
            return []

    async def start_device_code_flow(self) -> dict[str, Any]:
        """
        Initiate GitHub device code flow.
        Returns: { device_code, user_code, verification_uri, expires_in, interval }
        """
        client = await self._get_client()
        response = await client.post(
            self.DEVICE_CODE_URL,
            headers={"Accept": "application/json"},
            data={"client_id": self.CLIENT_ID, "scope": "read:user"},
        )
        response.raise_for_status()
        return response.json()

    async def poll_device_code(self, device_code: str) -> dict[str, Any]:
        """
        Poll for device code completion.
        Returns: { access_token } on success, or { error } while pending.
        """
        client = await self._get_client()
        response = await client.post(
            self.TOKEN_URL,
            headers={"Accept": "application/json"},
            data={
                "client_id": self.CLIENT_ID,
                "device_code": device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            },
        )
        response.raise_for_status()
        return response.json()

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
