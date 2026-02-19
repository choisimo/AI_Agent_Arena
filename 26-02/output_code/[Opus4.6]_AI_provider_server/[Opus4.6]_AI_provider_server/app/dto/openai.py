from __future__ import annotations

import time
import uuid
from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Chat Completions API
# ---------------------------------------------------------------------------

class OpenAIChatMessage(BaseModel):
    role: str
    content: str | list[Any] | None = None
    name: str | None = None
    tool_calls: list[Any] | None = None
    tool_call_id: str | None = None


class OpenAIStreamOptions(BaseModel):
    include_usage: bool = False


class OpenAIChatRequestDTO(BaseModel):
    model: str = Field(..., min_length=1, max_length=200)
    messages: list[OpenAIChatMessage] = Field(..., min_length=1)
    stream: bool = False
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1)
    max_completion_tokens: int | None = Field(default=None, ge=1)
    top_p: float | None = Field(default=None, ge=0, le=1)
    n: int = Field(default=1, ge=1, le=10)
    stop: str | list[str] | None = None
    presence_penalty: float | None = Field(default=None, ge=-2, le=2)
    frequency_penalty: float | None = Field(default=None, ge=-2, le=2)
    user: str | None = None
    stream_options: OpenAIStreamOptions | None = None

    def extract_last_user_message(self) -> str:
        for msg in reversed(self.messages):
            if msg.role == "user":
                if isinstance(msg.content, str):
                    return msg.content
                if isinstance(msg.content, list):
                    return "\n".join(
                        p.get("text", "") for p in msg.content if isinstance(p, dict) and p.get("type") == "text"
                    )
        return ""

    def extract_system_prompt(self) -> str | None:
        for msg in self.messages:
            if msg.role in ("system", "developer") and isinstance(msg.content, str):
                return msg.content
        return None

    def to_service_params(self, session_id: str | None = None) -> dict[str, Any]:
        return {
            "message": self.extract_last_user_message(),
            "session_id": session_id,
            "title": "OpenAI API Session",
            "system_prompt": self.extract_system_prompt(),
            "create_session_if_invalid": True,
        }

    @property
    def is_streaming(self) -> bool:
        return self.stream is True

    @property
    def should_include_usage(self) -> bool:
        return self.stream_options is not None and self.stream_options.include_usage


class OpenAIChatResponseDTO(BaseModel):
    """Transforms internal result to OpenAI Chat Completion format."""

    id: str = Field(default_factory=lambda: f"chatcmpl-{uuid.uuid4().hex[:24]}")
    object: str = "chat.completion"
    created: int = Field(default_factory=lambda: int(time.time()))
    model: str = ""
    choices: list[dict[str, Any]] = Field(default_factory=list)
    usage: dict[str, int] = Field(default_factory=dict)
    service_tier: str = "default"
    system_fingerprint: str | None = None

    @classmethod
    def from_result(
        cls,
        response_text: str,
        model: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
    ) -> OpenAIChatResponseDTO:
        return cls(
            model=model,
            choices=[
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": response_text,
                        "refusal": None,
                        "annotations": [],
                    },
                    "logprobs": None,
                    "finish_reason": "stop",
                },
            ],
            usage={
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        )


class OpenAIModelDTO(BaseModel):
    id: str
    object: str = "model"
    created: int = Field(default_factory=lambda: int(time.time()))
    owned_by: str = ""


class OpenAIModelsListDTO(BaseModel):
    object: str = "list"
    data: list[OpenAIModelDTO] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Stream Chunk
# ---------------------------------------------------------------------------

class OpenAIStreamChunkDTO:
    def __init__(self, request_id: str, model: str) -> None:
        self.request_id = request_id
        self.model = model
        self.created = int(time.time())

    def first_chunk(self) -> dict[str, Any]:
        return {
            "id": self.request_id,
            "object": "chat.completion.chunk",
            "created": self.created,
            "model": self.model,
            "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "logprobs": None, "finish_reason": None}],
        }

    def content_chunk(self, content: str) -> dict[str, Any]:
        return {
            "id": self.request_id,
            "object": "chat.completion.chunk",
            "created": self.created,
            "model": self.model,
            "choices": [{"index": 0, "delta": {"content": content}, "logprobs": None, "finish_reason": None}],
        }

    def final_chunk(self, usage: dict[str, int] | None = None) -> dict[str, Any]:
        chunk: dict[str, Any] = {
            "id": self.request_id,
            "object": "chat.completion.chunk",
            "created": self.created,
            "model": self.model,
            "choices": [{"index": 0, "delta": {}, "logprobs": None, "finish_reason": "stop"}],
        }
        if usage:
            chunk["usage"] = usage
        return chunk


# ---------------------------------------------------------------------------
# Responses API
# ---------------------------------------------------------------------------

class OpenAIResponsesRequestDTO(BaseModel):
    model: str = Field(..., min_length=1, max_length=200)
    input: str | list[Any] = Field(...)
    instructions: str | None = None
    stream: bool = False
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_output_tokens: int | None = Field(default=None, ge=1)
    top_p: float | None = Field(default=None, ge=0, le=1)

    def extract_user_message(self) -> str:
        if isinstance(self.input, str):
            return self.input
        parts: list[str] = []
        if isinstance(self.input, list):
            for item in self.input:
                if isinstance(item, str):
                    parts.append(item)
                elif isinstance(item, dict):
                    if item.get("type") == "message" and item.get("role") == "user":
                        content = item.get("content", "")
                        if isinstance(content, str):
                            parts.append(content)
                        elif isinstance(content, list):
                            for p in content:
                                if isinstance(p, dict) and p.get("type") in ("input_text", "text"):
                                    parts.append(p.get("text", ""))
                    elif item.get("type") == "input_text":
                        parts.append(item.get("text", ""))
        return "\n".join(parts)

    def to_service_params(self, session_id: str | None = None) -> dict[str, Any]:
        return {
            "message": self.extract_user_message(),
            "session_id": session_id,
            "title": "OpenAI Responses API Session",
            "system_prompt": self.instructions,
            "create_session_if_invalid": True,
        }

    @property
    def is_streaming(self) -> bool:
        return self.stream is True


class OpenAIResponsesResponseDTO(BaseModel):
    id: str = Field(default_factory=lambda: f"resp_{uuid.uuid4().hex[:24]}")
    object: str = "response"
    created_at: int = Field(default_factory=lambda: int(time.time()))
    model: str = ""
    status: str = "completed"
    output: list[dict[str, Any]] = Field(default_factory=list)
    usage: dict[str, int] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_result(
        cls,
        response_text: str,
        model: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> OpenAIResponsesResponseDTO:
        return cls(
            model=model,
            output=[
                {
                    "type": "message",
                    "id": f"msg_{uuid.uuid4().hex[:24]}",
                    "status": "completed",
                    "role": "assistant",
                    "content": [
                        {"type": "output_text", "text": response_text, "annotations": []},
                    ],
                },
            ],
            usage={
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
            },
        )
