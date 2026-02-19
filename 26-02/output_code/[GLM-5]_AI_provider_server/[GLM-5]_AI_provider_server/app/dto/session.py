"""Session DTOs for conversation management."""

from datetime import datetime
from typing import Any

from pydantic import Field

from app.dto.base import BaseDTO, IdMixin, PaginatedResponse, PaginationParams


class MessageDTO(BaseDTO):
    """Message DTO."""

    id: str
    role: str
    content: str | list[dict[str, Any]]
    created_at: datetime

    @classmethod
    def from_text(cls, id: str, role: str, text: str, created_at: datetime) -> "MessageDTO":
        """Create a message DTO from text."""
        return cls(id=id, role=role, content=text, created_at=created_at)


class SessionCreateRequest(BaseDTO):
    """Session creation request."""

    title: str = "New Session"
    system_prompt: str | None = None
    provider_id: str | None = None
    model_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class SessionUpdateRequest(BaseDTO):
    """Session update request."""

    title: str | None = None
    system_prompt: str | None = None
    provider_id: str | None = None
    model_id: str | None = None
    metadata: dict[str, Any] | None = None


class SessionDTO(BaseDTO, IdMixin):
    """Session DTO."""

    title: str
    status: str = "active"
    message_count: int = 0
    provider_id: str | None = None
    model_id: str | None = None
    created_at: datetime
    updated_at: datetime


class SessionDetailDTO(SessionDTO):
    """Detailed session with messages."""

    messages: list[MessageDTO] = Field(default_factory=list)
    system_prompt: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class SessionListParams(PaginationParams):
    """Session list query parameters."""

    status: str | None = None
    provider_id: str | None = None
    model_id: str | None = None


class SessionListResponse(PaginatedResponse[SessionDTO]):
    """Paginated session list response."""

    pass


class PromptRequest(BaseDTO):
    """Prompt request for sending a message."""

    message: str
    system_prompt: str | None = None
    no_reply: bool = False
    stream: bool = False
    temperature: float | None = None
    max_tokens: int | None = None


class PromptResponse(BaseDTO):
    """Prompt response."""

    session_id: str
    message_id: str
    response: dict[str, Any]
    provider: str
    model: str
    usage: dict[str, int] = Field(default_factory=dict)


class SessionAbortResponse(BaseDTO):
    """Session abort response."""

    session_id: str
    aborted: bool = True
    message: str = "Session aborted successfully"
