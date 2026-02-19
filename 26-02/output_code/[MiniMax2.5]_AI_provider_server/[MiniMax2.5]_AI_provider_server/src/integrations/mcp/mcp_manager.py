import asyncio
import logging
from typing import Any

from .mcp_client import MCPClient

logger = logging.getLogger(__name__)


class MCPManager:
    def __init__(self):
        self._clients: dict[str, MCPClient] = {}
        self._tools: dict[str, list[dict[str, Any]]] = {}
        self._lock = asyncio.Lock()

    async def add_server(self, server_id: str, server_url: str) -> None:
        async with self._lock:
            if server_id in self._clients:
                logger.warning(f"MCP server {server_id} already registered")
                return

            client = MCPClient(server_url)
            try:
                await client.initialize()
                tools = await client.list_tools()
                
                self._clients[server_id] = client
                self._tools[server_id] = tools
                
                logger.info(f"Added MCP server {server_id} with {len(tools)} tools")
            except Exception as e:
                logger.error(f"Failed to add MCP server {server_id}: {e}")
                raise

    async def remove_server(self, server_id: str) -> None:
        async with self._lock:
            if server_id in self._clients:
                await self._clients[server_id].close()
                del self._clients[server_id]
                del self._tools[server_id]
                logger.info(f"Removed MCP server {server_id}")

    async def call_tool(self, server_id: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if server_id not in self._clients:
            raise ValueError(f"MCP server {server_id} not found")
        
        return await self._clients[server_id].call_tool(tool_name, arguments)

    def list_tools(self, server_id: str | None = None) -> list[dict[str, Any]]:
        if server_id:
            return self._tools.get(server_id, [])
        
        all_tools = []
        for sid, tools in self._tools.items():
            for tool in tools:
                all_tools.append({**tool, "server_id": sid})
        return all_tools

    def list_servers(self) -> list[str]:
        return list(self._clients.keys())

    async def get_server_info(self, server_id: str) -> dict[str, Any] | None:
        if server_id not in self._clients:
            return None
        
        return {
            "server_id": server_id,
            "tools_count": len(self._tools.get(server_id, [])),
            "url": self._clients[server_id].server_url,
        }

    async def close_all(self) -> None:
        for client in self._clients.values():
            await client.close()
        self._clients.clear()
        self._tools.clear()
