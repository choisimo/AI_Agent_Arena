from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI

from app.config import get_settings

logger = logging.getLogger(__name__)


class MCPExtension:
    """Model Context Protocol server extension.

    Provides MCP-compatible endpoints for tool discovery and execution.
    Requires the 'mcp' optional dependency: pip install ai-provider-server[mcp]

    Usage:
        extension = MCPExtension()
        extension.register(app)
    """

    def __init__(self) -> None:
        self._tools: dict[str, dict[str, Any]] = {}
        self._resources: dict[str, dict[str, Any]] = {}

    def register(self, app: FastAPI) -> None:
        settings = get_settings()
        if not settings.mcp.enabled:
            logger.info("MCP extension disabled")
            return

        mcp_path = settings.mcp.http_path

        @app.post(mcp_path)
        async def mcp_handler(request: dict[str, Any]) -> dict[str, Any]:
            """Handle MCP JSON-RPC requests."""
            method = request.get("method", "")
            params = request.get("params", {})
            request_id = request.get("id")

            try:
                if method == "initialize":
                    return self._handle_initialize(request_id)
                elif method == "tools/list":
                    return self._handle_tools_list(request_id)
                elif method == "tools/call":
                    return await self._handle_tool_call(request_id, params)
                elif method == "resources/list":
                    return self._handle_resources_list(request_id)
                elif method == "resources/read":
                    return await self._handle_resource_read(request_id, params)
                else:
                    return {
                        "jsonrpc": "2.0",
                        "error": {"code": -32601, "message": f"Method not found: {method}"},
                        "id": request_id,
                    }
            except Exception as e:
                logger.error("MCP error: %s", e)
                return {
                    "jsonrpc": "2.0",
                    "error": {"code": -32603, "message": str(e)},
                    "id": request_id,
                }

        logger.info("MCP extension registered at %s", mcp_path)

    def register_tool(
        self,
        name: str,
        description: str,
        input_schema: dict[str, Any],
        handler: Any,
    ) -> None:
        self._tools[name] = {
            "name": name,
            "description": description,
            "inputSchema": input_schema,
            "handler": handler,
        }

    def register_resource(
        self,
        uri: str,
        name: str,
        description: str,
        handler: Any,
    ) -> None:
        self._resources[uri] = {
            "uri": uri,
            "name": name,
            "description": description,
            "handler": handler,
        }

    def _handle_initialize(self, request_id: Any) -> dict[str, Any]:
        settings = get_settings()
        return {
            "jsonrpc": "2.0",
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"listChanged": False},
                },
                "serverInfo": {
                    "name": settings.mcp.server_name,
                    "version": settings.mcp.server_version,
                },
            },
            "id": request_id,
        }

    def _handle_tools_list(self, request_id: Any) -> dict[str, Any]:
        tools = [
            {"name": t["name"], "description": t["description"], "inputSchema": t["inputSchema"]}
            for t in self._tools.values()
        ]
        return {"jsonrpc": "2.0", "result": {"tools": tools}, "id": request_id}

    async def _handle_tool_call(self, request_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        tool_name = params.get("name", "")
        tool = self._tools.get(tool_name)
        if not tool:
            return {
                "jsonrpc": "2.0",
                "error": {"code": -32602, "message": f"Tool not found: {tool_name}"},
                "id": request_id,
            }
        arguments = params.get("arguments", {})
        result = await tool["handler"](arguments)
        return {
            "jsonrpc": "2.0",
            "result": {"content": [{"type": "text", "text": str(result)}]},
            "id": request_id,
        }

    def _handle_resources_list(self, request_id: Any) -> dict[str, Any]:
        resources = [
            {"uri": r["uri"], "name": r["name"], "description": r["description"]}
            for r in self._resources.values()
        ]
        return {"jsonrpc": "2.0", "result": {"resources": resources}, "id": request_id}

    async def _handle_resource_read(self, request_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        uri = params.get("uri", "")
        resource = self._resources.get(uri)
        if not resource:
            return {
                "jsonrpc": "2.0",
                "error": {"code": -32602, "message": f"Resource not found: {uri}"},
                "id": request_id,
            }
        result = await resource["handler"](uri)
        return {
            "jsonrpc": "2.0",
            "result": {"contents": [{"uri": uri, "text": str(result)}]},
            "id": request_id,
        }
