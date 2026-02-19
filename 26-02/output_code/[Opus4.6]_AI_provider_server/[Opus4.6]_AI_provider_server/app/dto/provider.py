from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ProviderDTO(BaseModel):
    id: str
    name: str
    status: str = "active"
    auth_type: str = "none"
    models_count: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProviderListDTO(BaseModel):
    providers: list[ProviderDTO] = Field(default_factory=list)
    total: int = 0
