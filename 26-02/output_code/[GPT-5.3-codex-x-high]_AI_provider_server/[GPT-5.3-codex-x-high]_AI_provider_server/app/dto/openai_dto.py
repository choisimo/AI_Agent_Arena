from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ChatMessage(BaseModel):
    role: str
    content: str | list[dict[str, Any]]
    name: str | None = None


class ChatCompletionRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str | None = None
    messages: list[ChatMessage] = Field(min_length=1)
    stream: bool = False
    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int | None = None
    stop: str | list[str] | None = None

    def to_upstream_payload(self, provider_model_id: str) -> dict[str, Any]:
        payload = self.model_dump(exclude_none=True)
        payload["model"] = provider_model_id
        return payload


class ModelListResponse(BaseModel):
    object: str = "list"
    data: list[dict[str, Any]]


class ErrorResponse(BaseModel):
    error: dict[str, Any]
