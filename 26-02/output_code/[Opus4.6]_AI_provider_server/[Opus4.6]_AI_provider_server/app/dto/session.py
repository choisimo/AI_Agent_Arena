from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CreateSessionDTO(BaseModel):
    title: str = Field(default="New Session", min_length=1, max_length=200)


class SessionDTO(BaseModel):
    id: str
    title: str = ""
    created_at: float = 0.0
    updated_at: float = 0.0
    provider_id: str | None = None
    model_id: str | None = None
    message_count: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


class SessionListDTO(BaseModel):
    sessions: list[SessionDTO] = Field(default_factory=list)
    total: int = 0
