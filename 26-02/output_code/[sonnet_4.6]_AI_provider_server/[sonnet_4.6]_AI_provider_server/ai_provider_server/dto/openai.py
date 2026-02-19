"""OpenAI-compatible DTO schemas."""
from __future__ import annotations

import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: str
    content: str | list[Any]
    name: str | None = None


class OpenAIChatRequest(BaseModel):
    model: str = Field(default="gpt-4o")
    messages: list[ChatMessage]
    temperature: float | None = None
    max_tokens: int | None = None
    top_p: float | None = None
    stop: str | list[str] | None = None
    stream: bool = False
    stream_options: dict[str, Any] | None = None
    n: int | None = None
    presence_penalty: float | None = None
    frequency_penalty: float | None = None
    user: str | None = None

    def to_messages_list(self) -> list[dict[str, Any]]:
        return [
            {"role": m.role, "content": m.content}
            for m in self.messages
        ]

    def extract_system_prompt(self) -> str | None:
        for m in self.messages:
            if m.role == "system":
                return m.content if isinstance(m.content, str) else str(m.content)
        return None

    def extract_user_message(self) -> str:
        for m in reversed(self.messages):
            if m.role == "user":
                if isinstance(m.content, str):
                    return m.content
                if isinstance(m.content, list):
                    return " ".join(
                        p.get("text", "") for p in m.content if p.get("type") == "text"
                    )
        return ""

    def is_streaming(self) -> bool:
        return self.stream

    def should_include_usage(self) -> bool:
        return bool(self.stream_options and self.stream_options.get("include_usage"))


class OpenAIChatResponseChoice(BaseModel):
    index: int = 0
    message: dict[str, Any]
    finish_reason: str = "stop"


class OpenAIChatResponseUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class OpenAIChatResponse(BaseModel):
    id: str = Field(default_factory=lambda: f"chatcmpl-{uuid.uuid4().hex[:12]}")
    object: str = "chat.completion"
    created: int = Field(default_factory=lambda: int(time.time()))
    model: str
    choices: list[OpenAIChatResponseChoice]
    usage: OpenAIChatResponseUsage

    @classmethod
    def from_text(
        cls,
        text: str,
        model: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
    ) -> "OpenAIChatResponse":
        return cls(
            model=model,
            choices=[
                OpenAIChatResponseChoice(
                    message={"role": "assistant", "content": text},
                    finish_reason="stop",
                )
            ],
            usage=OpenAIChatResponseUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            ),
        )


class OpenAIModelResponse(BaseModel):
    id: str
    object: str = "model"
    created: int = Field(default_factory=lambda: int(time.time()))
    owned_by: str = "ai-provider-server"
    permission: list = Field(default_factory=list)
    root: str | None = None
    parent: str | None = None


class OpenAIModelsResponse(BaseModel):
    object: str = "list"
    data: list[OpenAIModelResponse]


class ResponsesInputItem(BaseModel):
    type: str = "message"
    role: str = "user"
    content: str | list[Any]


class OpenAIResponsesRequest(BaseModel):
    model: str = Field(default="gpt-4o")
    input: str | list[ResponsesInputItem]
    temperature: float | None = None
    max_output_tokens: int | None = None
    stream: bool = False

    def extract_user_message(self) -> str:
        if isinstance(self.input, str):
            return self.input
        for item in self.input:
            if item.role == "user":
                if isinstance(item.content, str):
                    return item.content
                if isinstance(item.content, list):
                    return " ".join(
                        p.get("text", "") for p in item.content if p.get("type") == "text"
                    )
        return ""

    def to_messages_list(self) -> list[dict[str, Any]]:
        if isinstance(self.input, str):
            return [{"role": "user", "content": self.input}]
        return [
            {"role": item.role, "content": item.content}
            for item in self.input
        ]

    def is_streaming(self) -> bool:
        return self.stream


class OpenAIResponsesResponse(BaseModel):
    id: str = Field(default_factory=lambda: f"resp-{uuid.uuid4().hex[:12]}")
    object: str = "response"
    created_at: int = Field(default_factory=lambda: int(time.time()))
    model: str
    output: list[dict[str, Any]]
    usage: dict[str, int] = Field(default_factory=dict)
    status: str = "completed"

    @classmethod
    def from_text(
        cls,
        text: str,
        model: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> "OpenAIResponsesResponse":
        return cls(
            model=model,
            output=[
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": text}],
                }
            ],
            usage={
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
            },
        )
