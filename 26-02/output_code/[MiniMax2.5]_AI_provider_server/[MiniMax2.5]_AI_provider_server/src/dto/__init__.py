from pydantic import BaseModel, Field
from typing import Any


class ChatMessageDTO(BaseModel):
    role: str
    content: str | list


class ChatCompletionRequestDTO(BaseModel):
    model: str
    messages: list[ChatMessageDTO]
    temperature: float | None = None
    max_tokens: int | None = None
    top_p: float | None = None
    stop: str | list[str] | None = None
    stream: bool = False
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | dict[str, Any] | None = None
    presence_penalty: float | None = None
    frequency_penalty: float | None = None
    user: str | None = None


class ChatCompletionResponseDTO(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: list[dict[str, Any]]
    usage: dict[str, int]


class ModelListDTO(BaseModel):
    object: str = "list"
    data: list[dict[str, Any]]


class ModelDTO(BaseModel):
    id: str
    object: str = "model"
    created: int
    owned_by: str
    permission: list = []
    root: str
    parent: str | None = None


class ProviderConfigDTO(BaseModel):
    provider_id: str
    base_url: str
    auth_type: str
    api_key: str | None = None
    organization: str | None = None
    project: str | None = None
    timeout: float = 120.0
    max_retries: int = 3
    custom_endpoints: dict[str, str] = {}


class ErrorResponseDTO(BaseModel):
    error: dict[str, Any]


class HealthCheckDTO(BaseModel):
    status: str
    providers: list[str]
    models_count: int
    cache_age: int


class EmbeddingRequestDTO(BaseModel):
    model: str
    input: str | list[str]
    encoding_format: str = "float"


class EmbeddingResponseDTO(BaseModel):
    object: str = "list"
    data: list[dict[str, Any]]
    model: str
    usage: dict[str, int]


__all__ = [
    "ChatMessageDTO",
    "ChatCompletionRequestDTO",
    "ChatCompletionResponseDTO",
    "ModelListDTO",
    "ModelDTO",
    "ProviderConfigDTO",
    "ErrorResponseDTO",
    "HealthCheckDTO",
    "EmbeddingRequestDTO",
    "EmbeddingResponseDTO",
]
