from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class JsonRpcRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    jsonrpc: str = "2.0"
    id: str | int | None = None
    method: str
    params: dict[str, Any] | None = None


class JsonRpcSuccessResponse(BaseModel):
    jsonrpc: str = "2.0"
    id: str | int | None = None
    result: dict[str, Any]


class JsonRpcErrorData(BaseModel):
    code: int
    message: str
    data: dict[str, Any] | None = None


class JsonRpcErrorResponse(BaseModel):
    jsonrpc: str = "2.0"
    id: str | int | None = None
    error: JsonRpcErrorData
