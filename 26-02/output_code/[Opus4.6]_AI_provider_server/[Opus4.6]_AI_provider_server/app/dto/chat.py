from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChatRequestDTO(BaseModel):
    message: str = Field(..., min_length=1)
    session_id: str | None = None
    title: str = "Auto Session"
    system_prompt: str | None = None
    stream: bool = False
    model: str | None = None
    provider: str | None = None
    create_session_if_invalid: bool = True

    def to_service_params(self, external_session_id: str | None = None) -> dict[str, Any]:
        return {
            "message": self.message,
            "session_id": external_session_id or self.session_id,
            "title": self.title,
            "system_prompt": self.system_prompt,
            "model": self.model,
            "provider": self.provider,
            "create_session_if_invalid": self.create_session_if_invalid,
        }


class ChatResponseDTO(BaseModel):
    session_id: str
    session_created: bool = False
    original_session_id: str | None = None
    message_id: str | None = None
    response: dict[str, Any] = Field(default_factory=dict)
    system_prompt_injected: bool = False
    meta: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_chat_result(cls, result: Any) -> ChatResponseDTO:
        return cls(
            session_id=result.session_id,
            session_created=result.session_created,
            original_session_id=result.original_session_id,
            message_id=result.message_id,
            response={"text": result.response_text},
            system_prompt_injected=result.system_prompt_injected,
            meta=result.metadata,
        )
