"""Chat completion DTOs for OpenAI-compatible API."""

from typing import Any, Literal

from pydantic import Field

from app.dto.base import BaseDTO


class ChatMessageContent(BaseDTO):
    """Content part for multimodal messages."""

    type: Literal["text", "image_url"]
    text: str | None = None
    image_url: dict[str, str] | None = None


class ChatMessage(BaseDTO):
    """A single chat message."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str | list[ChatMessageContent] | None = None
    name: str | None = None
    tool_calls: list[dict[str, Any]] | None = None
    tool_call_id: str | None = None


class ChatCompletionRequest(BaseDTO):
    """Chat completion request (OpenAI compatible)."""

    model: str
    messages: list[ChatMessage]
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    n: int = Field(default=1, ge=1)
    stream: bool = False
    stop: str | list[str] | None = None
    max_tokens: int | None = Field(default=None, ge=1)
    presence_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    frequency_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    logit_bias: dict[str, float] | None = None
    user: str | None = None
    response_format: dict[str, str] | None = None
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | dict[str, Any] | None = None

    def get_text_content(self) -> str:
        """Extract text content from messages."""
        texts = []
        for msg in self.messages:
            if isinstance(msg.content, str):
                texts.append(msg.content)
            elif isinstance(msg.content, list):
                for part in msg.content:
                    if part.type == "text" and part.text:
                        texts.append(part.text)
        return "\n".join(texts)


class ChatCompletionChoice(BaseDTO):
    """A single completion choice."""

    index: int
    message: ChatMessage
    finish_reason: str | None = None
    logprobs: dict[str, Any] | None = None


class Usage(BaseDTO):
    """Token usage information."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatCompletionResponse(BaseDTO):
    """Chat completion response (OpenAI compatible)."""

    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: list[ChatCompletionChoice]
    usage: Usage = Field(default_factory=Usage)
    system_fingerprint: str | None = None


class ChatCompletionChunk(BaseDTO):
    """Streaming chat completion chunk."""

    id: str
    object: str = "chat.completion.chunk"
    created: int
    model: str
    choices: list[dict[str, Any]]
    system_fingerprint: str | None = None


class ChatCompletionStreamDelta(BaseDTO):
    """Delta content for streaming."""

    role: str | None = None
    content: str | None = None
    tool_calls: list[dict[str, Any]] | None = None


class ChatCompletionStreamChoice(BaseDTO):
    """Streaming choice."""

    index: int
    delta: ChatCompletionStreamDelta
    finish_reason: str | None = None
    logprobs: dict[str, Any] | None = None
