from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


HttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]


class IntegrationRelayRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    method: HttpMethod = "GET"
    path: str = "/"
    query: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    body: dict[str, Any] | list[Any] | None = None


class IntegrationTargetInfo(BaseModel):
    id: str
    base_url: str
    enabled: bool = True
