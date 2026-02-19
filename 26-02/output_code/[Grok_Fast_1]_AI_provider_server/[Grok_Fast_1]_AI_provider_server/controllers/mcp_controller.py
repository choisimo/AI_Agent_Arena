"""
MCP (Model Context Protocol) controller.
Provides MCP server endpoints for external integrations.
"""

from fastapi import APIRouter, Request, Response, HTTPException
from typing import Dict, Any
import json

from config.settings import get_settings


router = APIRouter()


@router.post("/mcp")
async def mcp_endpoint(request: Request, response: Response) -> Any:
    """MCP server endpoint."""
    settings = get_settings()

    if not settings.mcp.enabled:
        raise HTTPException(status_code=404, detail="MCP is disabled")

    try:
        # Parse MCP request
        mcp_request = await request.json()

        # For now, return a basic MCP response
        # In a full implementation, this would integrate with MCP SDK
        mcp_response = {
            "jsonrpc": "2.0",
            "id": mcp_request.get("id"),
            "result": {
                "capabilities": {
                    "tools": {},
                    "resources": {},
                    "prompts": {},
                },
                "serverInfo": {
                    "name": "AI Provider Server",
                    "version": "1.0.0",
                },
            },
        }

        response.headers["Content-Type"] = "application/json"
        return mcp_response

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"MCP request failed: {str(e)}")


@router.get("/mcp/tools")
async def list_mcp_tools() -> Dict[str, Any]:
    """List available MCP tools."""
    settings = get_settings()

    if not settings.mcp.enabled:
        raise HTTPException(status_code=404, detail="MCP is disabled")

    # Return available tools
    tools = [
        {
            "name": "chat_completion",
            "description": "Perform AI chat completion",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "messages": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "role": {"type": "string"},
                                "content": {"type": "string"},
                            },
                            "required": ["role", "content"],
                        },
                    },
                    "model": {"type": "string"},
                    "temperature": {"type": "number"},
                },
                "required": ["messages"],
            },
        },
        {
            "name": "list_models",
            "description": "List available AI models",
            "inputSchema": {
                "type": "object",
                "properties": {},
            },
        },
    ]

    return {
        "tools": tools,
    }


@router.post("/mcp/tools/{tool_name}/call")
async def call_mcp_tool(tool_name: str, request: Request) -> Dict[str, Any]:
    """Call an MCP tool."""
    settings = get_settings()

    if not settings.mcp.enabled:
        raise HTTPException(status_code=404, detail="MCP is disabled")

    try:
        tool_request = await request.json()
        arguments = tool_request.get("arguments", {})

        if tool_name == "chat_completion":
            # Handle chat completion tool
            from services.ai_service import get_ai_service
            from domain.models import ChatRequest

            ai_service = get_ai_service()
            domain_request = ChatRequest(
                messages=arguments.get("messages", []),
                model=arguments.get("model", "default"),
                temperature=arguments.get("temperature", 0.7),
            )

            result = await ai_service.chat(domain_request)

            return {
                "content": [
                    {
                        "type": "text",
                        "text": result.message.content,
                    }
                ],
            }

        elif tool_name == "list_models":
            # Handle list models tool
            from services.ai_service import get_provider_service

            provider_service = get_provider_service()
            models = await provider_service.get_available_models()

            model_list = [model.id for model in models]

            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"Available models: {', '.join(model_list)}",
                    }
                ],
            }

        else:
            raise HTTPException(status_code=404, detail=f"Tool {tool_name} not found")

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Tool call failed: {str(e)}")


@router.get("/mcp/resources")
async def list_mcp_resources() -> Dict[str, Any]:
    """List available MCP resources."""
    settings = get_settings()

    if not settings.mcp.enabled:
        raise HTTPException(status_code=404, detail="MCP is disabled")

    # Return available resources
    resources = [
        {
            "uri": "ai://models",
            "name": "Available AI Models",
            "description": "List of all available AI models",
            "mimeType": "application/json",
        },
        {
            "uri": "ai://providers",
            "name": "AI Providers",
            "description": "List of configured AI providers",
            "mimeType": "application/json",
        },
    ]

    return {
        "resources": resources,
    }


@router.get("/mcp/resources/{resource_uri:path}")
async def get_mcp_resource(resource_uri: str) -> Dict[str, Any]:
    """Get an MCP resource."""
    settings = get_settings()

    if not settings.mcp.enabled:
        raise HTTPException(status_code=404, detail="MCP is disabled")

    try:
        if resource_uri == "ai://models":
            from services.ai_service import get_provider_service

            provider_service = get_provider_service()
            models = await provider_service.get_available_models()

            model_data = [model.to_dict() for model in models]

            return {
                "contents": [
                    {
                        "uri": resource_uri,
                        "mimeType": "application/json",
                        "text": json.dumps(model_data, indent=2),
                    }
                ],
            }

        elif resource_uri == "ai://providers":
            from services.ai_service import get_provider_service

            provider_service = get_provider_service()
            providers = await provider_service.list_providers()

            provider_data = [p.to_dict() for p in providers]

            return {
                "contents": [
                    {
                        "uri": resource_uri,
                        "mimeType": "application/json",
                        "text": json.dumps(provider_data, indent=2),
                    }
                ],
            }

        else:
            raise HTTPException(status_code=404, detail=f"Resource {resource_uri} not found")

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Resource retrieval failed: {str(e)}")
