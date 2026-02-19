"""Session DTO schemas."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CreateSessionRequest(BaseModel):
    title: str = Field("New Session", min_length=1)


class SessionResponse(BaseModel):
    id: str
    title: str
    created_at: str | None = None
    updated_at: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class SessionListResponse(BaseModel):
    sessions: list[SessionResponse]
    total: int


class MessageResponse(BaseModel):
    id: str
    role: str
    content: str
    created_at: str | None = None


class MessageListResponse(BaseModel):
    session_id: str
    messages: list[MessageResponse]
    total: int


class PromptRequest(BaseModel):
    message: str = Field(..., min_length=1)
    no_reply: bool = Field(False, alias="noReply")
    create_if_invalid: bool = Field(True, alias="createIfInvalid")
    title: str = Field("Auto Session")

    model_config = {"populate_by_name": True}
