from __future__ import annotations

import os
from typing import Any

import httpx

from app.config.settings import Settings
from app.domain.errors import ProviderAuthError, ProviderRequestError
from app.domain.integration_models import IntegrationTarget


class IntegrationHttpClient:
    """HTTP client for relaying requests to external integration targets."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._client: httpx.AsyncClient | None = None

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            timeout = httpx.Timeout(
                self._settings.request_timeout_seconds,
                connect=self._settings.connect_timeout_seconds,
            )
            self._client = httpx.AsyncClient(timeout=timeout)
        return self._client

    async def relay(
        self,
        target: IntegrationTarget,
        method: str,
        path: str,
        query: dict[str, str],
        headers: dict[str, str],
        body: dict[str, Any] | list[Any] | None,
    ) -> dict[str, Any]:
        if not target.enabled:
            raise ProviderRequestError(target.id, "Integration target is disabled")

        url = self._build_url(target.base_url, path)
        merged_headers = dict(target.default_headers)
        merged_headers.update(headers)
        self._apply_auth_headers(target, merged_headers)

        client = await self._get_client()

        try:
            response = await client.request(
                method=method,
                url=url,
                params=query,
                headers=merged_headers,
                json=body,
                timeout=target.timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise ProviderRequestError(target.id, f"Integration request failed: {exc}") from exc

        parsed_body: Any
        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type:
            try:
                parsed_body = response.json()
            except ValueError:
                parsed_body = {"raw": response.text}
        else:
            parsed_body = {"raw": response.text}

        return {
            "status_code": response.status_code,
            "headers": dict(response.headers),
            "body": parsed_body,
        }

    @staticmethod
    def _build_url(base_url: str, path: str) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            return path
        suffix = path if path.startswith("/") else f"/{path}"
        return f"{base_url}{suffix}"

    @staticmethod
    def _apply_auth_headers(target: IntegrationTarget, headers: dict[str, str]) -> None:
        if target.auth_type == "none":
            return
        if target.auth_type != "api_key":
            raise ProviderAuthError(f"Unsupported integration auth type: {target.auth_type}")
        if not target.api_key_env:
            raise ProviderAuthError(f"Integration target '{target.id}' missing api_key_env")

        api_key = os.getenv(target.api_key_env)
        if not api_key:
            raise ProviderAuthError(
                f"Integration target env '{target.api_key_env}' is missing"
            )

        header_value = (
            f"{target.auth_scheme} {api_key}" if target.auth_scheme else api_key
        )
        headers[target.auth_header] = header_value
