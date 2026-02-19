from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class OpenAIChatMessageDto(BaseModel):
    role: str
    content: Any = None
    tool_calls: Any | None = None


class OpenAIChatCompletionsRequestDto(BaseModel):
    model: str
    messages: list[OpenAIChatMessageDto]

    stream: bool = False
    temperature: float | None = None
    max_tokens: int | None = None
    top_p: float | None = None
    stop: str | list[str] | None = None

    extra: dict[str, Any] = Field(default_factory=dict)

    model_config = {
        "extra": "allow",
    }


class OpenAIResponsesRequestDto(BaseModel):
    model: str
    input: Any

    stream: bool = False

    model_config = {
        "extra": "allow",
    }
