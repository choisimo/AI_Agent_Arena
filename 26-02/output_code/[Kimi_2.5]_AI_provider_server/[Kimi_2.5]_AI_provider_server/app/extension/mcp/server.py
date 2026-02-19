"""
MCP (Model Context Protocol) Server Extension

Implements MCP protocol for:
- Tool registration and execution
- Resource management
- Server capability advertisement
"""

from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass
from abc import ABC, abstractmethod
import json

from fastapi import FastAPI, APIRouter, Request
from fastapi.responses import JSONResponse


@dataclass
class MCPTool:
    """MCP Tool definition"""
    name: str
    description: str
    parameters: Dict[str, Any]
    handler: Callable


@dataclass
class MCPResource:
    """MCP Resource definition"""
    uri: str
    name: str
    description: str
    mime_type: str
    handler: Callable


class MCPServer:
    """MCP Server implementation"""
    
    def __init__(self, name: str = "ai-provider-mcp", version: str = "1.0.0"):
        self.name = name
        self.version = version
        self.tools: Dict[str, MCPTool] = {}
        self.resources: Dict[str, MCPResource] = {}
        self.router = APIRouter(prefix="/mcp")
        self._setup_routes()
    
    def _setup_routes(self):
        """Setup MCP protocol routes"""
        
        @self.router.get("/info")
        async def info():
            """Server information"""
            return {
                "name": self.name,
                "version": self.version,
                "capabilities": {
                    "tools": {
                        "listChanged": True
                    },
                    "resources": {
                        "subscribe": True,
                        "listChanged": True
                    }
                }
            }
        
        @self.router.get("/tools")
        async def list_tools():
            """List available tools"""
            return {
                "tools": [
                    {
                        "name": tool.name,
                        "description": tool.description,
                        "inputSchema": tool.parameters
                    }
                    for tool in self.tools.values()
                ]
            }
        
        @self.router.post("/tools/call")
        async def call_tool(request: Request):
            """Call a tool"""
            body = await request.json()
            tool_name = body.get("name")
            arguments = body.get("arguments", {})
            
            tool = self.tools.get(tool_name)
            if not tool:
                return JSONResponse(
                    status_code=404,
                    content={
                        "content": [{"type": "text", "text": f"Tool '{tool_name}' not found"}],
                        "isError": True
                    }
                )
            
            try:
                result = await tool.handler(**arguments) if asyncio.iscoroutinefunction(tool.handler) else tool.handler(**arguments)
                return {
                    "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
                    "isError": False
                }
            except Exception as e:
                return {
                    "content": [{"type": "text", "text": f"Error: {str(e)}"}],
                    "isError": True
                }
        
        @self.router.get("/resources")
        async def list_resources():
            """List available resources"""
            return {
                "resources": [
                    {
                        "uri": resource.uri,
                        "name": resource.name,
                        "description": resource.description,
                        "mimeType": resource.mime_type
                    }
                    for resource in self.resources.values()
                ]
            }
        
        @self.router.get("/resources/{resource_uri:path}")
        async def read_resource(resource_uri: str):
            """Read a resource"""
            resource = self.resources.get(resource_uri)
            if not resource:
                return JSONResponse(
                    status_code=404,
                    content={"error": f"Resource '{resource_uri}' not found"}
                )
            
            try:
                result = await resource.handler() if asyncio.iscoroutinefunction(resource.handler) else resource.handler()
                return {
                    "contents": [{
                        "uri": resource.uri,
                        "mimeType": resource.mime_type,
                        "text": json.dumps(result, indent=2) if isinstance(result, (dict, list)) else str(result)
                    }]
                }
            except Exception as e:
                return JSONResponse(
                    status_code=500,
                    content={"error": str(e)}
                )
    
    def register_tool(
        self,
        name: str,
        description: str,
        parameters: Dict[str, Any],
        handler: Callable
    ):
        """Register a tool"""
        self.tools[name] = MCPTool(
            name=name,
            description=description,
            parameters=parameters,
            handler=handler
        )
    
    def register_resource(
        self,
        uri: str,
        name: str,
        description: str,
        mime_type: str,
        handler: Callable
    ):
        """Register a resource"""
        self.resources[uri] = MCPResource(
            uri=uri,
            name=name,
            description=description,
            mime_type=mime_type,
            handler=handler
        )
    
    def attach_to_app(self, app: FastAPI):
        """Attach MCP router to FastAPI app"""
        app.include_router(self.router)


# Global server instance
_mcp_server: Optional[MCPServer] = None


async def init_mcp(app: FastAPI):
    """Initialize MCP server"""
    global _mcp_server
    
    from app.config.settings import get_config
    config = get_config()
    
    _mcp_server = MCPServer(
        name=config.mcp.server_name,
        version=config.mcp.server_version
    )
    
    # Register built-in tools
    _register_chat_tool()
    _register_model_info_resource()
    
    _mcp_server.attach_to_app(app)


async def shutdown_mcp():
    """Shutdown MCP server"""
    global _mcp_server
    _mcp_server = None


def get_mcp_server() -> Optional[MCPServer]:
    """Get MCP server instance"""
    return _mcp_server


def _register_chat_tool():
    """Register chat tool with MCP"""
    if not _mcp_server:
        return
    
    async def chat_handler(message: str, model: Optional[str] = None) -> Dict:
        """Chat with AI"""
        from app.service.ai_service import get_ai_service
        ai_service = get_ai_service()
        
        result = await ai_service.chat(
            message=message,
            model=model
        )
        return result
    
    _mcp_server.register_tool(
        name="chat",
        description="Send a message to the AI and get a response",
        parameters={
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "The message to send to the AI"
                },
                "model": {
                    "type": "string",
                    "description": "Optional model ID to use"
                }
            },
            "required": ["message"]
        },
        handler=chat_handler
    )


def _register_model_info_resource():
    """Register model info resource with MCP"""
    if not _mcp_server:
        return
    
    async def get_models() -> List[Dict]:
        """Get available models"""
        from app.service.provider_service import get_provider_service
        provider_service = get_provider_service()
        
        models = await provider_service.get_all_models()
        return [model.to_dict() for model in models.values()]
    
    _mcp_server.register_resource(
        uri="ai://models",
        name="Available Models",
        description="List of all available AI models",
        mime_type="application/json",
        handler=get_models
    )


# Import asyncio for async handlers
import asyncio
