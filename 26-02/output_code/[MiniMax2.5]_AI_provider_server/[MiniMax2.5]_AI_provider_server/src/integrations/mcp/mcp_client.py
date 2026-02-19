import asyncio
import json
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class MCPClient:
    def __init__(self, server_url: str, timeout: float = 30.0):
        self.server_url = server_url
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def initialize(self) -> dict[str, Any]:
        client = await self._get_client()
        response = await client.post(
            f"{self.server_url}/initialize",
            json={"protocolVersion": "2024-11-05", "capabilities": {}},
        )
        response.raise_for_status()
        return response.json()

    async def list_tools(self) -> list[dict[str, Any]]:
        client = await self._get_client()
        response = await client.post(f"{self.server_url}/tools/list")
        response.raise_for_status()
        data = response.json()
        return data.get("tools", [])

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        client = await self._get_client()
        response = await client.post(
            f"{self.server_url}/tools/call",
            json={"name": name, "arguments": arguments},
        )
        response.raise_for_status()
        return response.json()

    async def list_resources(self) -> list[dict[str, Any]]:
        client = await self._get_client()
        response = await client.post(f"{self.server_url}/resources/list")
        response.raise_for_status()
        data = response.json()
        return data.get("resources", [])

    async def read_resource(self, uri: str) -> dict[str, Any]:
        client = await self._get_client()
        response = await client.post(
            f"{self.server_url}/resources/read",
            json={"uri": uri},
        )
        response.raise_for_status()
        return response.json()

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
