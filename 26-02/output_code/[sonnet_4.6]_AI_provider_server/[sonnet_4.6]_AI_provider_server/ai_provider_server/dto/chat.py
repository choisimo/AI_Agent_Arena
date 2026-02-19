"""Chat DTO schemas."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="User message")
    session_id: str | None = Field(None, alias="sessionId")
    title: str = Field("Auto Session", description="Session title if creating new")
    system_prompt: str | None = Field(None, alias="systemPrompt")
    model: str | None = Field(None, description="Model override (provider/model or model)")
    stream: bool = Field(False)

    model_config = {"populate_by_name": True}


class ChatResponse(BaseModel):
    session_id: str = Field(..., alias="sessionId")
    session_created: bool = Field(..., alias="sessionCreated")
    original_session_id: str | None = Field(None, alias="originalSessionId")
    message_id: str | None = Field(None, alias="messageId")
    response: dict[str, Any]
    system_prompt_injected: bool = Field(False, alias="systemPromptInjected")

    model_config = {"populate_by_name": True}
