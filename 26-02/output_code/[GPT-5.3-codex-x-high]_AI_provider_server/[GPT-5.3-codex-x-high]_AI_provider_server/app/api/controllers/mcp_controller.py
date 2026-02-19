from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import get_container
from app.container import AppContainer
from app.domain.errors import MCPMethodNotFoundError, RegistryError
from app.dto.mcp_dto import (
    JsonRpcErrorData,
    JsonRpcErrorResponse,
    JsonRpcRequest,
    JsonRpcSuccessResponse,
)

router = APIRouter(prefix="/mcp", tags=["MCP"])


@router.post("")
async def handle_mcp(
    request: JsonRpcRequest,
    container: AppContainer = Depends(get_container),
) -> dict:
    if not container.settings.mcp_enabled:
        raise HTTPException(status_code=404, detail="MCP endpoint is disabled")

    try:
        result = await container.mcp_service.handle(request.method, request.params)
        response = JsonRpcSuccessResponse(id=request.id, result=result)
        return response.model_dump()
    except MCPMethodNotFoundError as exc:
        response = JsonRpcErrorResponse(
            id=request.id,
            error=JsonRpcErrorData(code=-32601, message=str(exc)),
        )
        return response.model_dump()
    except RegistryError as exc:
        response = JsonRpcErrorResponse(
            id=request.id,
            error=JsonRpcErrorData(code=-32602, message=str(exc)),
        )
        return response.model_dump()
    except Exception as exc:  # noqa: BLE001
        response = JsonRpcErrorResponse(
            id=request.id,
            error=JsonRpcErrorData(code=-32603, message="Internal error", data={"detail": str(exc)}),
        )
        return response.model_dump()
