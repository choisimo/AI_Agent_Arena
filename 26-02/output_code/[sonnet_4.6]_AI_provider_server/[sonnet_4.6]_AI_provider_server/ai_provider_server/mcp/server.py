"""
MCP Server: exposes AI provider capabilities as MCP tools.
Extensible via tool registration pattern.
"""
from __future__ import annotations

import logging
from typing import Any

from ..config import get_settings

logger = logging.getLogger(__name__)


class MCPServer:
    """
    Lightweight MCP server wrapper.
    Registers tools for: chat, session management, model listing.
    Designed to be mounted as a FastAPI route via StreamableHTTPServerTransport.
    """

    def __init__(self, name: str, version: str) -> None:
        self.name = name
        self.version = version
        self._server = None

    def _build(self) -> Any:
        try:
            from mcp.server import Server
            from mcp.server.models import InitializationOptions
            from mcp.types import (
                CallToolResult,
                ListToolsResult,
                TextContent,
                Tool,
            )
        except ImportError:
            raise ImportError(
                "MCP package not installed. Install with: pip install 'ai-provider-server[mcp]'"
            )

        server = Server(self.name)

        @server.list_tools()
        async def list_tools() -> list[Tool]:
            return [
                Tool(
                    name="chat",
                    description="Send a message to the AI and get a response.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "message": {"type": "string", "description": "User message"},
                            "session_id": {"type": "string", "description": "Session ID (optional)"},
                            "system_prompt": {"type": "string", "description": "System prompt (optional)"},
                        },
                        "required": ["message"],
                    },
                ),
                Tool(
                    name="list_models",
                    description="List available AI models.",
                    inputSchema={"type": "object", "properties": {}},
                ),
                Tool(
                    name="create_session",
                    description="Create a new AI conversation session.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "title": {"type": "string", "description": "Session title"},
                        },
                    },
                ),
                Tool(
                    name="list_sessions",
                    description="List all active sessions.",
                    inputSchema={"type": "object", "properties": {}},
                ),
            ]

        @server.call_tool()
        async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
            from ..services.ai_service import get_ai_service
            from ..services.provider_resolver import get_provider_resolver
            from ..services.session_service import get_session_service

            if name == "chat":
                ai_service = get_ai_service()
                result = await ai_service.chat(
                    message=arguments["message"],
                    session_id=arguments.get("session_id"),
                    system_prompt=arguments.get("system_prompt"),
                )
                return [TextContent(type="text", text=result.response_text)]

            elif name == "list_models":
                resolver = get_provider_resolver()
                models = await resolver.list_available()
                import json
                return [TextContent(type="text", text=json.dumps(models, indent=2))]

            elif name == "create_session":
                session_service = get_session_service()
                session = await session_service.create(arguments.get("title", "MCP Session"))
                import json
                return [TextContent(type="text", text=json.dumps(session, indent=2))]

            elif name == "list_sessions":
                session_service = get_session_service()
                sessions = await session_service.list_sessions()
                import json
                return [TextContent(type="text", text=json.dumps(sessions, indent=2))]

            else:
                return [TextContent(type="text", text=f"Unknown tool: {name}")]

        return server

    def get_server(self) -> Any:
        if self._server is None:
            self._server = self._build()
        return self._server


def create_mcp_server() -> MCPServer:
    settings = get_settings()
    return MCPServer(
        name=settings.mcp.server_name,
        version=settings.mcp.server_version,
    )
