"""DTO (Data Transfer Object) layer: Pydantic v2 request/response schemas."""
from .chat import ChatRequest, ChatResponse
from .openai import (
    OpenAIChatRequest,
    OpenAIChatResponse,
    OpenAIModelsResponse,
    OpenAIModelResponse,
    OpenAIResponsesRequest,
    OpenAIResponsesResponse,
)
from .session import (
    CreateSessionRequest,
    SessionResponse,
    SessionListResponse,
    MessageListResponse,
)
from .admin import (
    CreateApiKeyRequest,
    ApiKeyResponse,
    ApiKeyListResponse,
)

__all__ = [
    "ChatRequest",
    "ChatResponse",
    "OpenAIChatRequest",
    "OpenAIChatResponse",
    "OpenAIModelsResponse",
    "OpenAIModelResponse",
    "OpenAIResponsesRequest",
    "OpenAIResponsesResponse",
    "CreateSessionRequest",
    "SessionResponse",
    "SessionListResponse",
    "MessageListResponse",
    "CreateApiKeyRequest",
    "ApiKeyResponse",
    "ApiKeyListResponse",
]
