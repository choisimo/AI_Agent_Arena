from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

import httpx

from app.services.http_client_service import HttpClientService
from app.providers.auth_strategies import AuthStrategy
from app.utils.errors import UpstreamError
from app.utils.url import join_url


class OpenAICompatibleProvider:
    def __init__(self, provider_id: str, base_url: str, auth: AuthStrategy, http_client: HttpClientService):
        self.provider_id = provider_id
        self.base_url = base_url
        self._auth = auth
        self._http_client = http_client

    async def list_models(self) -> dict[str, Any]:
        client = await self._http_client.get_client()
        headers = await self._auth.get_auth_headers()
        url = join_url(self.base_url, "/models")

        resp = await client.get(url, headers=headers)
        if resp.status_code >= 400:
            raise UpstreamError(
                f"Upstream models list failed ({self.provider_id})",
                status_code=resp.status_code,
                detail=resp.text,
            )
        return resp.json()

    async def chat_completions(self, payload: dict[str, Any], stream: bool) -> dict[str, Any] | AsyncGenerator[str, None]:
        client = await self._http_client.get_client()
        headers = await self._auth.get_auth_headers()
        url = join_url(self.base_url, "/chat/completions")

        if not stream:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400:
                raise UpstreamError(
                    f"Upstream chat.completions failed ({self.provider_id})",
                    status_code=resp.status_code,
                    detail=resp.text,
                )
            return resp.json()

        async def gen() -> AsyncGenerator[str, None]:
            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                if resp.status_code >= 400:
                    text = await resp.aread()
                    raise UpstreamError(
                        f"Upstream chat.completions stream failed ({self.provider_id})",
                        status_code=resp.status_code,
                        detail=text.decode("utf-8", errors="replace"),
                    )
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    if line.startswith("data: "):
                        yield f"{line}\n\n"
                    else:
                        yield f"data: {line}\n\n"

        return gen()

    async def responses(self, payload: dict[str, Any], stream: bool) -> dict[str, Any] | AsyncGenerator[str, None]:
        client = await self._http_client.get_client()
        headers = await self._auth.get_auth_headers()
        url = join_url(self.base_url, "/responses")

        if not stream:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400:
                raise UpstreamError(
                    f"Upstream responses failed ({self.provider_id})",
                    status_code=resp.status_code,
                    detail=resp.text,
                )
            return resp.json()

        async def gen() -> AsyncGenerator[str, None]:
            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                if resp.status_code >= 400:
                    text = await resp.aread()
                    raise UpstreamError(
                        f"Upstream responses stream failed ({self.provider_id})",
                        status_code=resp.status_code,
                        detail=text.decode("utf-8", errors="replace"),
                    )
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    if line.startswith("data: "):
                        yield f"{line}\n\n"
                    else:
                        yield f"data: {line}\n\n"

        return gen()
