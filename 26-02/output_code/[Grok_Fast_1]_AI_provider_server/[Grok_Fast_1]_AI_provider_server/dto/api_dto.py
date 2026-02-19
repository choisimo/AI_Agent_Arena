"""
Data Transfer Objects for API request/response validation and serialization.
"""

from typing import Dict, List, Optional, Any, Union
from pydantic import BaseModel, Field, validator
from datetime import datetime

from domain.models import MessageRole


class ChatRequestDto(BaseModel):
    """DTO for chat completion requests."""
    messages: List[Dict[str, Any]] = Field(..., min_items=1)
    model: Optional[str] = None
    provider: Optional[str] = None
    temperature: float = Field(0.7, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(None, gt=0)
    stream: bool = False
    system_prompt: Optional[str] = None
    session_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @validator("messages")
    def validate_messages(cls, v):
        """Validate message format."""
        if not v:
            raise ValueError("At least one message is required")

        for msg in v:
            if not isinstance(msg, dict):
                raise ValueError("Each message must be a dictionary")
            if "role" not in msg or "content" not in msg:
                raise ValueError("Each message must have 'role' and 'content' fields")
            if msg["role"] not in ["system", "user", "assistant", "tool"]:
                raise ValueError("Message role must be one of: system, user, assistant, tool")
            if not isinstance(msg["content"], str):
                raise ValueError("Message content must be a string")

        return v

    def with_external_session_id(self, session_id: str) -> 'ChatRequestDto':
        """Create a copy with external session ID."""
        data = self.model_dump()
        data["session_id"] = session_id
        return ChatRequestDto(**data)


class ChatResponseDto(BaseModel):
    """DTO for chat completion responses."""
    session_id: str
    response: Dict[str, Any]
    model: str
    provider: str
    usage: Optional[Dict[str, Any]] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    meta: Dict[str, Any] = Field(default_factory=dict)

    def get_meta(self) -> Dict[str, Any]:
        """Get metadata for response."""
        return {
            "timestamp": self.timestamp.isoformat(),
            "model": self.model,
            "provider": self.provider,
            **self.meta,
        }


class PromptRequestDto(BaseModel):
    """DTO for prompt requests."""
    message: str = Field(..., min_length=1)
    no_reply: bool = False
    create_if_invalid: bool = True
    title: Optional[str] = None
    model: Optional[str] = None
    provider: Optional[str] = None
    temperature: float = Field(0.7, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(None, gt=0)


class CreateSessionDto(BaseModel):
    """DTO for session creation."""
    title: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None


class SessionResponseDto(BaseModel):
    """DTO for session responses."""
    session: Dict[str, Any]
    meta: Dict[str, Any] = Field(default_factory=dict)

    def to_json(self) -> Dict[str, Any]:
        """Convert to JSON representation."""
        return {
            "data": self.session,
            "meta": self.meta,
        }


class SessionListResponseDto(BaseModel):
    """DTO for session list responses."""
    sessions: List[Dict[str, Any]]
    meta: Dict[str, Any] = Field(default_factory=dict)

    def to_json(self) -> Dict[str, Any]:
        """Convert to JSON representation."""
        return {
            "data": self.sessions,
            "meta": self.meta,
        }


class MessageListResponseDto(BaseModel):
    """DTO for message list responses."""
    messages: List[Dict[str, Any]]
    session_id: str
    meta: Dict[str, Any] = Field(default_factory=dict)

    def to_json(self) -> Dict[str, Any]:
        """Convert to JSON representation."""
        return {
            "data": self.messages,
            "meta": {
                "session_id": self.session_id,
                **self.meta,
            },
        }


class ActionResponseDto(BaseModel):
    """DTO for action responses (create, delete, abort)."""
    action: str
    target_id: str
    meta: Dict[str, Any] = Field(default_factory=dict)


# OpenAI Compatible DTOs

class OpenAIMessageDto(BaseModel):
    """OpenAI message format DTO."""
    role: str
    content: str
    name: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_call_id: Optional[str] = None

    @validator("role")
    def validate_role(cls, v):
        if v not in ["system", "user", "assistant", "tool"]:
            raise ValueError("Role must be one of: system, user, assistant, tool")
        return v


class OpenAIChatRequestDto(BaseModel):
    """OpenAI chat completion request DTO."""
    messages: List[OpenAIMessageDto] = Field(..., min_items=1)
    model: str
    frequency_penalty: float = 0.0
    logit_bias: Optional[Dict[str, float]] = None
    logprobs: Optional[bool] = None
    top_logprobs: Optional[int] = None
    max_tokens: Optional[int] = None
    n: int = 1
    presence_penalty: float = 0.0
    response_format: Optional[Dict[str, Any]] = None
    seed: Optional[int] = None
    stop: Optional[Union[str, List[str]]] = None
    stream: bool = False
    temperature: Optional[float] = 1.0
    top_p: Optional[float] = 1.0
    tools: Optional[List[Dict[str, Any]]] = None
    tool_choice: Optional[Union[str, Dict[str, Any]]] = None
    user: Optional[str] = None

    def is_streaming(self) -> bool:
        """Check if this is a streaming request."""
        return self.stream

    def should_include_usage(self) -> bool:
        """Check if usage should be included in response."""
        return self.stream_options.get("include_usage", False) if self.stream_options else False

    def to_noai_code_params(self, session_id: str) -> Dict[str, Any]:
        """Convert to NoAI Code parameters."""
        return {
            "sessionId": session_id,
            "messages": [msg.model_dump() for msg in self.messages],
            "model": self.model,
            "temperature": self.temperature,
            "maxTokens": self.max_tokens,
            "stream": self.stream,
        }


class OpenAIChatResponseDto(BaseModel):
    """OpenAI chat completion response DTO."""
    response: Dict[str, Any]
    model: str
    messages: List[OpenAIMessageDto]
    usage: Optional[Dict[str, Any]] = None

    def to_openai_format(self) -> Dict[str, Any]:
        """Convert to OpenAI API format."""
        return {
            "id": f"chatcmpl_{int(datetime.utcnow().timestamp())}",
            "object": "chat.completion",
            "created": int(datetime.utcnow().timestamp()),
            "model": self.model,
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": self.response.get("text", ""),
                },
                "finish_reason": "stop",
            }],
            "usage": self.usage or {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            },
        }


class OpenAIModelsResponseDto(BaseModel):
    """OpenAI models list response DTO."""
    models: List[Dict[str, Any]]

    def to_openai_format(self) -> Dict[str, Any]:
        """Convert to OpenAI models API format."""
        return {
            "object": "list",
            "data": self.models,
        }


class OpenAIModelResponseDto(BaseModel):
    """OpenAI single model response DTO."""
    model: Dict[str, Any]

    def to_openai_format(self) -> Dict[str, Any]:
        """Convert to OpenAI model API format."""
        return self.model


class OpenAIResponsesRequestDto(BaseModel):
    """OpenAI responses API request DTO."""
    input: Union[str, List[Dict[str, Any]]]
    model: str
    instructions: Optional[str] = None
    max_output_tokens: Optional[int] = None
    previous_response_id: Optional[str] = None
    stream: bool = False
    temperature: float = 1.0
    tool_choice: Optional[Union[str, Dict[str, Any]]] = None
    tools: Optional[List[Dict[str, Any]]] = None
    top_p: float = 1.0
    truncation: Optional[str] = None

    def is_streaming(self) -> bool:
        """Check if this is a streaming request."""
        return self.stream

    def extract_user_message(self) -> str:
        """Extract user message from input."""
        if isinstance(self.input, str):
            return self.input
        elif isinstance(self.input, list):
            # Extract text from structured input
            texts = []
            for item in self.input:
                if item.get("type") == "text":
                    texts.append(item.get("text", ""))
            return " ".join(texts)
        return ""

    def to_noai_code_params(self, session_id: str) -> Dict[str, Any]:
        """Convert to NoAI Code parameters."""
        return {
            "sessionId": session_id,
            "message": self.extract_user_message(),
            "model": self.model,
            "temperature": self.temperature,
            "maxTokens": self.max_output_tokens,
            "stream": self.stream,
        }


class OpenAIResponsesResponseDto(BaseModel):
    """OpenAI responses API response DTO."""
    response: Dict[str, Any]
    model: str
    input: Union[str, List[Dict[str, Any]]]
    usage: Optional[Dict[str, Any]] = None

    def to_openai_format(self) -> Dict[str, Any]:
        """Convert to OpenAI responses API format."""
        return {
            "id": f"resp_{int(datetime.utcnow().timestamp())}",
            "object": "response",
            "created_at": int(datetime.utcnow().timestamp()),
            "status": "completed",
            "model": self.model,
            "input": self.input,
            "output": [{
                "type": "text",
                "text": self.response.get("text", ""),
            }],
            "usage": self.usage or {
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
            },
        }


# Health and System DTOs

class HealthResponseDto(BaseModel):
    """Health check response DTO."""
    status: str
    noaicode: Dict[str, Any]
    redis: Dict[str, Any]
    chat_ui: Optional[str] = None
    timestamp: str
    meta: Dict[str, Any] = Field(default_factory=dict)


class ProviderListResponseDto(BaseModel):
    """Provider list response DTO."""
    providers: List[Dict[str, Any]]
    meta: Dict[str, Any] = Field(default_factory=dict)


class AgentListResponseDto(BaseModel):
    """Agent list response DTO."""
    agents: List[Dict[str, Any]]
    meta: Dict[str, Any] = Field(default_factory=dict)


class ProjectListResponseDto(BaseModel):
    """Project list response DTO."""
    projects: List[Dict[str, Any]]
    meta: Dict[str, Any] = Field(default_factory=dict)


class ConfigResponseDto(BaseModel):
    """Configuration response DTO."""
    config: Dict[str, Any]
    meta: Dict[str, Any] = Field(default_factory=dict)
