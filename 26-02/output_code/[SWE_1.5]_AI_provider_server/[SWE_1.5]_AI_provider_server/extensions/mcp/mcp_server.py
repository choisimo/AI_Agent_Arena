"""
MCP (Model Context Protocol) Server Integration

Provides MCP server capabilities for the AI Provider Server.
"""

import asyncio
import json
from typing import Any, Dict, List, Optional, Union

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server import Server
from mcp.server.models import InitializationOptions
from mcp.types import (
    CallToolRequest,
    CallToolResult,
    GetPromptRequest,
    GetPromptResult,
    ListPromptsRequest,
    ListPromptsResult,
    ListResourcesRequest,
    ListResourcesResult,
    ListToolsRequest,
    ListToolsResult,
    ReadResourceRequest,
    ReadResourceResult,
    TextContent,
)

from config.settings import get_settings
from services.provider import ProviderService
from utils.logger import get_logger
from utils.errors import MCPError

logger = get_logger(__name__)


class MCPServerManager:
    """Manages MCP server integration."""

    def __init__(self, provider_service: ProviderService):
        self.provider_service = provider_service
        self.settings = get_settings()
        self.server = Server("ai-provider-server")
        self._setup_handlers()
        self._mcp_clients: Dict[str, ClientSession] = {}

    def _setup_handlers(self):
        """Setup MCP server handlers."""
        
        @self.server.list_tools()
        async def list_tools() -> ListToolsResult:
            """List available tools."""
            tools = [
                {
                    "name": "list_providers",
                    "description": "List all AI providers",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "enabled_only": {
                                "type": "boolean",
                                "description": "Filter enabled providers only",
                                "default": False,
                            },
                        },
                    },
                },
                {
                    "name": "list_models",
                    "description": "List available AI models",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "provider": {
                                "type": "string",
                                "description": "Filter by provider name",
                            },
                            "capability": {
                                "type": "string",
                                "enum": ["chat", "completions", "embeddings", "vision", "function_calling"],
                                "description": "Filter by model capability",
                            },
                            "include_deprecated": {
                                "type": "boolean",
                                "description": "Include deprecated models",
                                "default": False,
                            },
                        },
                    },
                },
                {
                    "name": "sync_provider",
                    "description": "Sync models from a provider",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "provider_name": {
                                "type": "string",
                                "description": "Name of the provider to sync",
                            },
                            "force_refresh": {
                                "type": "boolean",
                                "description": "Force refresh even if cache is valid",
                                "default": False,
                            },
                        },
                        "required": ["provider_name"],
                    },
                },
                {
                    "name": "check_provider_health",
                    "description": "Check health of a provider",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "provider_name": {
                                "type": "string",
                                "description": "Name of the provider to check",
                            },
                        },
                        "required": ["provider_name"],
                    },
                },
                {
                    "name": "analyze_topology",
                    "description": "Analyze provider topology for conflicts",
                    "inputSchema": {
                        "type": "object",
                        "properties": {},
                    },
                },
            ]
            
            # Add tools from connected MCP clients
            for client_name, client in self._mcp_clients.items():
                try:
                    result = await client.list_tools()
                    for tool in result.tools:
                        tool["name"] = f"{client_name}_{tool['name']}"
                        tools.append(tool)
                except Exception as e:
                    logger.error(f"Failed to list tools from MCP client {client_name}: {e}")
            
            return ListToolsResult(tools=tools)

        @self.server.call_tool()
        async def call_tool(name: str, arguments: Dict[str, Any]) -> CallToolResult:
            """Handle tool calls."""
            try:
                # Check if this is a client tool
                if "_" in name:
                    client_name, tool_name = name.split("_", 1)
                    if client_name in self._mcp_clients:
                        client = self._mcp_clients[client_name]
                        result = await client.call_tool(tool_name, arguments)
                        return result
                
                # Handle built-in tools
                if name == "list_providers":
                    return await self._handle_list_providers(arguments)
                elif name == "list_models":
                    return await self._handle_list_models(arguments)
                elif name == "sync_provider":
                    return await self._handle_sync_provider(arguments)
                elif name == "check_provider_health":
                    return await self._handle_check_provider_health(arguments)
                elif name == "analyze_topology":
                    return await self._handle_analyze_topology(arguments)
                else:
                    raise MCPError(f"Unknown tool: {name}")
                    
            except Exception as e:
                logger.error(f"Tool call failed for {name}: {e}")
                return CallToolResult(
                    content=[TextContent(type="text", text=f"Error: {str(e)}")],
                    isError=True,
                )

        @self.server.list_resources()
        async def list_resources() -> ListResourcesResult:
            """List available resources."""
            resources = [
                {
                    "uri": "ai-provider://providers",
                    "name": "AI Providers",
                    "description": "List of all AI providers",
                    "mimeType": "application/json",
                },
                {
                    "uri": "ai-provider://models",
                    "name": "AI Models",
                    "description": "List of all AI models",
                    "mimeType": "application/json",
                },
                {
                    "uri": "ai-provider://topology",
                    "name": "Provider Topology",
                    "description": "Provider topology analysis",
                    "mimeType": "application/json",
                },
            ]
            return ListResourcesResult(resources=resources)

        @self.server.read_resource()
        async def read_resource(uri: str) -> ReadResourceResult:
            """Read resource content."""
            try:
                if uri == "ai-provider://providers":
                    providers = await self.provider_service.get_all_providers()
                    content = json.dumps([p.dict() for p in providers.providers], indent=2)
                elif uri == "ai-provider://models":
                    models = await self.provider_service.get_active_models()
                    content = json.dumps([m.dict() for m in models], indent=2)
                elif uri == "ai-provider://topology":
                    topology = await self.provider_service.analyze_topology()
                    content = json.dumps(topology.dict(), indent=2)
                else:
                    raise MCPError(f"Unknown resource: {uri}")
                
                return ReadResourceResult(
                    contents=[TextContent(type="text", text=content)]
                )
                
            except Exception as e:
                logger.error(f"Failed to read resource {uri}: {e}")
                raise MCPError(f"Failed to read resource: {e}")

        @self.server.list_prompts()
        async def list_prompts() -> ListPromptsResult:
            """List available prompts."""
            prompts = [
                {
                    "name": "provider_analysis",
                    "description": "Analyze provider configuration and suggest improvements",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "provider_name": {
                                "type": "string",
                                "description": "Specific provider to analyze (optional)",
                            },
                        },
                    },
                },
                {
                    "name": "model_recommendation",
                    "description": "Get model recommendations based on requirements",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "capability": {
                                "type": "string",
                                "enum": ["chat", "completions", "embeddings", "vision", "function_calling"],
                                "description": "Required capability",
                            },
                            "max_cost": {
                                "type": "number",
                                "description": "Maximum cost per 1M tokens (optional)",
                            },
                            "min_context": {
                                "type": "integer",
                                "description": "Minimum context length (optional)",
                            },
                        },
                        "required": ["capability"],
                    },
                },
            ]
            return ListPromptsResult(prompts=prompts)

        @self.server.get_prompt()
        async def get_prompt(name: str, arguments: Optional[Dict[str, Any]] = None) -> GetPromptResult:
            """Get prompt content."""
            try:
                if name == "provider_analysis":
                    return await self._handle_provider_analysis_prompt(arguments or {})
                elif name == "model_recommendation":
                    return await self._handle_model_recommendation_prompt(arguments or {})
                else:
                    raise MCPError(f"Unknown prompt: {name}")
                    
            except Exception as e:
                logger.error(f"Failed to get prompt {name}: {e}")
                raise MCPError(f"Failed to get prompt: {e}")

    async def _handle_list_providers(self, arguments: Dict[str, Any]) -> CallToolResult:
        """Handle list_providers tool call."""
        enabled_only = arguments.get("enabled_only", False)
        providers = await self.provider_service.get_all_providers(enabled_only=enabled_only)
        
        content = json.dumps({
            "providers": [p.dict() for p in providers.providers],
            "total": providers.total,
            "enabled": providers.enabled,
            "disabled": providers.disabled,
        }, indent=2)
        
        return CallToolResult(
            content=[TextContent(type="text", text=content)]
        )

    async def _handle_list_models(self, arguments: Dict[str, Any]) -> CallToolResult:
        """Handle list_models tool call."""
        from dtos.provider import ModelListRequest, ModelCapability
        
        request = ModelListRequest(
            provider=arguments.get("provider"),
            capability=ModelCapability(arguments["capability"]) if arguments.get("capability") else None,
            include_deprecated=arguments.get("include_deprecated", False),
            limit=1000,
        )
        
        result = await self.provider_service.list_models(request)
        
        content = json.dumps({
            "models": [m.dict() for m in result.models],
            "total": result.total,
            "has_more": result.has_more,
        }, indent=2)
        
        return CallToolResult(
            content=[TextContent(type="text", text=content)]
        )

    async def _handle_sync_provider(self, arguments: Dict[str, Any]) -> CallToolResult:
        """Handle sync_provider tool call."""
        from dtos.provider import ProviderSyncRequest
        
        request = ProviderSyncRequest(
            provider_name=arguments["provider_name"],
            force_refresh=arguments.get("force_refresh", False),
        )
        
        result = await self.provider_service.sync_provider_models(request)
        
        content = json.dumps(result.dict(), indent=2)
        
        return CallToolResult(
            content=[TextContent(type="text", text=content)]
        )

    async def _handle_check_provider_health(self, arguments: Dict[str, Any]) -> CallToolResult:
        """Handle check_provider_health tool call."""
        provider_name = arguments["provider_name"]
        health = await self.provider_service.check_provider_health(provider_name)
        
        content = json.dumps(health.dict(), indent=2)
        
        return CallToolResult(
            content=[TextContent(type="text", text=content)]
        )

    async def _handle_analyze_topology(self, arguments: Dict[str, Any]) -> CallToolResult:
        """Handle analyze_topology tool call."""
        topology = await self.provider_service.analyze_topology()
        
        content = json.dumps(topology.dict(), indent=2)
        
        return CallToolResult(
            content=[TextContent(type="text", text=content)]
        )

    async def _handle_provider_analysis_prompt(self, arguments: Dict[str, Any]) -> GetPromptResult:
        """Handle provider_analysis prompt."""
        provider_name = arguments.get("provider_name")
        
        if provider_name:
            provider = await self.provider_service.get_provider(provider_name)
            if not provider:
                raise MCPError(f"Provider '{provider_name}' not found")
            
            content = f"""
Analyze the following AI provider configuration:

Provider: {provider.name}
Type: {provider.type}
Base URL: {provider.base_url}
Enabled: {provider.enabled}
Priority: {provider.priority}
Capabilities: {', '.join(provider.capabilities)}
Timeout: {provider.timeout}s
Max Retries: {provider.max_retries}

Please analyze this configuration and provide:
1. Security recommendations
2. Performance optimization suggestions
3. Best practices for this provider type
4. Potential issues or concerns
5. Configuration improvements
"""
        else:
            topology = await self.provider_service.analyze_topology()
            content = f"""
Analyze the following AI provider topology:

Total Providers: {len(topology.conflicts) + sum(len(v) for v in topology.conflicts.values())}
Conflicts: {topology.has_conflicts}
Recommendations: {len(topology.recommendations)}

Please analyze this topology and provide:
1. Overall architecture assessment
2. Conflict resolution strategies
3. Redundancy and reliability improvements
4. Performance optimization suggestions
5. Security considerations
"""
        
        return GetPromptResult(
            description=f"Provider analysis for {provider_name or 'all providers'}",
            messages=[{"role": "user", "content": {"type": "text", "text": content.strip()}}]
        )

    async def _handle_model_recommendation_prompt(self, arguments: Dict[str, Any]) -> GetPromptResult:
        """Handle model_recommendation prompt."""
        capability = arguments["capability"]
        max_cost = arguments.get("max_cost")
        min_context = arguments.get("min_context")
        
        from dtos.provider import ModelCapability
        
        models = await self.provider_service.get_models_by_capability(ModelCapability(capability))
        
        # Filter by cost and context if specified
        if max_cost is not None:
            models = [m for m in models if m.input_cost <= max_cost]
        
        if min_context is not None:
            models = [m for m in models if m.context_length >= min_context]
        
        # Sort by cost (ascending) then context (descending)
        models.sort(key=lambda m: (m.input_cost, -m.context_length))
        
        content = f"""
Model Recommendations for {capability} capability:

Requirements:
- Max cost per 1M tokens: {max_cost or 'unlimited'}
- Min context length: {min_context or 'unspecified'}

Top 5 Recommendations:
"""
        
        for i, model in enumerate(models[:5], 1):
            content += f"""
{i}. {model.name} ({model.provider})
   - Context: {model.context_length:,} tokens
   - Cost: ${model.input_cost}/1M input, ${model.output_cost}/1M output
   - Capabilities: {', '.join(model.capabilities)}
"""
        
        return GetPromptResult(
            description=f"Model recommendations for {capability}",
            messages=[{"role": "user", "content": {"type": "text", "text": content.strip()}}]
        )

    async def connect_mcp_client(self, name: str, server_params: StdioServerParameters) -> None:
        """Connect to an MCP client."""
        try:
            client = stdio_client(server_params)
            session = await client.__aenter__()
            
            # Initialize the session
            await session.initialize()
            
            self._mcp_clients[name] = session
            logger.info(f"Connected MCP client: {name}")
            
        except Exception as e:
            logger.error(f"Failed to connect MCP client {name}: {e}")
            raise MCPError(f"Failed to connect MCP client: {e}")

    async def disconnect_mcp_client(self, name: str) -> None:
        """Disconnect from an MCP client."""
        if name in self._mcp_clients:
            try:
                session = self._mcp_clients[name]
                await session.__aexit__(None, None, None)
                del self._mcp_clients[name]
                logger.info(f"Disconnected MCP client: {name}")
            except Exception as e:
                logger.error(f"Failed to disconnect MCP client {name}: {e}")

    async def run_server(self) -> None:
        """Run the MCP server."""
        if not self.settings.mcp.enabled:
            logger.info("MCP server is disabled")
            return
        
        try:
            # Connect to configured MCP clients
            for client_name, client_config in self.settings.mcp.server_configs.items():
                if client_config.get("enabled", True):
                    server_params = StdioServerParameters(
                        command=client_config.get("command"),
                        args=client_config.get("args", []),
                        env=client_config.get("env"),
                    )
                    await self.connect_mcp_client(client_name, server_params)
            
            # Run the server
            from mcp.server.stdio import stdio_server
            
            async with stdio_server() as (read_stream, write_stream):
                await self.server.run(
                    read_stream,
                    write_stream,
                    InitializationOptions(
                        server_name="ai-provider-server",
                        server_version="1.0.0",
                        capabilities=self.server.get_capabilities(
                            notification_options=None,
                            experimental_capabilities=None,
                        ),
                    ),
                )
                
        except Exception as e:
            logger.error(f"MCP server error: {e}")
            raise MCPError(f"MCP server error: {e}")
        finally:
            # Cleanup MCP clients
            for client_name in list(self._mcp_clients.keys()):
                await self.disconnect_mcp_client(client_name)

    def get_server(self) -> Server:
        """Get the MCP server instance."""
        return self.server
