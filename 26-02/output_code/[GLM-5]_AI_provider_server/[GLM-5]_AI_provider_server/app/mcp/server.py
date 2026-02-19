"""MCP Server implementation for AI Provider."""

import json
from typing import Any

import structlog
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent, ImageContent, EmbeddedResource

from app.config.settings import get_settings
from app.service.model_registry import get_model_registry
from app.service.chat_service import get_chat_service

logger = structlog.get_logger()


class AIProviderMCPServer:
    """MCP Server for AI Provider integration."""

    def __init__(self) -> None:
        settings = get_settings()
        self.server = Server(settings.mcp.server_name)
        self._setup_handlers()

    def _setup_handlers(self) -> None:
        """Set up MCP server handlers."""

        @self.server.list_tools()
        async def list_tools() -> list[Tool]:
            """List available MCP tools."""
            return [
                Tool(
                    name="list_models",
                    description="List available AI models",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "free_only": {
                                "type": "boolean",
                                "description": "Only list free models",
                            }
                        },
                    },
                ),
                Tool(
                    name="chat",
                    description="Send a chat message to an AI model",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "model": {
                                "type": "string",
                                "description": "Model ID (e.g., 'opencode/gpt-5-nano')",
                            },
                            "message": {
                                "type": "string",
                                "description": "The message to send",
                            },
                            "system_prompt": {
                                "type": "string",
                                "description": "Optional system prompt",
                            },
                        },
                        "required": ["model", "message"],
                    },
                ),
                Tool(
                    name="get_model_info",
                    description="Get detailed information about a specific model",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "model_id": {
                                "type": "string",
                                "description": "Model ID to look up",
                            },
                        },
                        "required": ["model_id"],
                    },
                ),
            ]

        @self.server.call_tool()
        async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
            """Handle tool calls."""
            try:
                if name == "list_models":
                    return await self._handle_list_models(arguments)
                elif name == "chat":
                    return await self._handle_chat(arguments)
                elif name == "get_model_info":
                    return await self._handle_get_model_info(arguments)
                else:
                    return [TextContent(type="text", text=f"Unknown tool: {name}")]
            except Exception as e:
                logger.error("Tool call failed", tool=name, error=str(e))
                return [TextContent(type="text", text=f"Error: {str(e)}")]

    async def _handle_list_models(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Handle list_models tool call."""
        registry = get_model_registry()
        free_only = arguments.get("free_only", True)

        if free_only:
            models = registry.get_free_models()
        else:
            models = registry.get_all_models()

        model_list = [
            {
                "id": f"{m.provider_id}/{m.id}",
                "name": m.name,
                "is_free": m.is_free,
                "context_length": m.context_window.max_input_tokens,
            }
            for m in models[:20]  # Limit output
        ]

        return [TextContent(type="text", text=json.dumps(model_list, indent=2))]

    async def _handle_chat(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Handle chat tool call."""
        from app.dto.chat import ChatCompletionRequest, ChatMessage

        model = arguments["model"]
        message = arguments["message"]
        system_prompt = arguments.get("system_prompt")

        messages = []
        if system_prompt:
            messages.append(ChatMessage(role="system", content=system_prompt))
        messages.append(ChatMessage(role="user", content=message))

        request = ChatCompletionRequest(model=model, messages=messages)

        service = get_chat_service()
        response = await service.complete(request)

        content = response.choices[0].message.content
        if isinstance(content, list):
            content = " ".join(p.get("text", "") for p in content if p.get("type") == "text")

        return [TextContent(type="text", text=content)]

    async def _handle_get_model_info(self, arguments: dict[str, Any]) -> list[TextContent]:
        """Handle get_model_info tool call."""
        model_id = arguments["model_id"]
        registry = get_model_registry()

        result = registry.find_model(model_id)
        if not result:
            return [TextContent(type="text", text=f"Model '{model_id}' not found")]

        provider, model = result
        info = {
            "id": f"{provider.id}/{model.id}",
            "name": model.name,
            "provider": provider.name,
            "is_free": model.is_free,
            "status": model.status,
            "context_window": {
                "input": model.context_window.max_input_tokens,
                "output": model.context_window.max_output_tokens,
            },
            "capabilities": {
                "text": model.capabilities.supports_text,
                "vision": model.capabilities.supports_vision,
                "audio": model.capabilities.supports_audio,
                "tool_call": model.capabilities.supports_tool_call,
            },
            "cost": {
                "input_per_token": model.cost.input_per_token,
                "output_per_token": model.cost.output_per_token,
            },
        }

        return [TextContent(type="text", text=json.dumps(info, indent=2))]

    async def run(self) -> None:
        """Run the MCP server."""
        async with stdio_server() as (read_stream, write_stream):
            await self.server.run(
                read_stream,
                write_stream,
                self.server.create_initialization_options(),
            )


def create_mcp_server() -> AIProviderMCPServer:
    """Create an MCP server instance."""
    return AIProviderMCPServer()


async def run_mcp_server() -> None:
    """Run the MCP server."""
    server = create_mcp_server()
    await server.run()
