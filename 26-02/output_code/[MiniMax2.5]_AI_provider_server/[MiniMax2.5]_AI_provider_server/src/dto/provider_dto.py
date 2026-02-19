from pydantic import BaseModel, Field
from typing import Any


class ChatMessageDTO(BaseModel):
    role: str = Field(..., description="Message role: system, user, or assistant")
    content: str | list = Field(..., description="Message content")


class ChatCompletionRequestDTO(BaseModel):
    model: str = Field(..., description="Model identifier")
    messages: list[ChatMessageDTO] = Field(..., description="List of messages")
    temperature: float | None = Field(None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(None, ge=1)
    top_p: float | None = Field(None, ge=0.0, le=1.0)
    stop: str | list[str] | None = None
    stream: bool = False
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | dict[str, Any] | None = None
    presence_penalty: float | None = Field(None, ge=-2.0, le=2.0)
    frequency_penalty: float | None = Field(None, ge=-2.0, le=2.0)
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
