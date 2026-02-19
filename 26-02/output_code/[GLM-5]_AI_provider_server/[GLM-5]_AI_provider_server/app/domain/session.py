"""Session domain entity for conversation management."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any
from uuid import uuid4

from app.domain.base import AuditableMixin, EntityId, TimestampMixin


class MessageRole(str, Enum):
    """Message role types."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class SessionStatus(str, Enum):
    """Session status types."""

    ACTIVE = "active"
    IDLE = "idle"
    COMPLETED = "completed"
    ABORTED = "aborted"
    ERROR = "error"


@dataclass
class MessagePart:
    """A part of a message (text, image, etc.)."""

    type: str = "text"
    text: str | None = None
    image_url: dict[str, str] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Message:
    """A message in a conversation."""

    id: str = field(default_factory=lambda: str(uuid4()))
    role: MessageRole = MessageRole.USER
    parts: list[MessagePart] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def text_content(self) -> str:
        """Get text content from parts."""
        texts = [p.text for p in self.parts if p.type == "text" and p.text]
        return "\n".join(texts)

    @classmethod
    def from_text(cls, role: MessageRole, text: str) -> "Message":
        """Create a message from simple text."""
        return cls(role=role, parts=[MessagePart(type="text", text=text)])

    def to_openai_format(self) -> dict[str, Any]:
        """Convert to OpenAI message format."""
        if len(self.parts) == 1 and self.parts[0].type == "text":
            return {"role": self.role.value, "content": self.parts[0].text}

        content = []
        for part in self.parts:
            if part.type == "text":
                content.append({"type": "text", "text": part.text})
            elif part.type == "image_url":
                content.append({"type": "image_url", "image_url": part.image_url})

        return {"role": self.role.value, "content": content}


@dataclass
class Session(EntityId, TimestampMixin, AuditableMixin):
    """Conversation session entity."""

    id: str = field(default_factory=lambda: str(uuid4()))
    title: str = "New Session"
    status: SessionStatus = SessionStatus.ACTIVE
    messages: list[Message] = field(default_factory=list)
    provider_id: str | None = None
    model_id: str | None = None
    system_prompt: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def message_count(self) -> int:
        """Get the number of messages in the session."""
        return len(self.messages)

    @property
    def last_message(self) -> Message | None:
        """Get the last message in the session."""
        return self.messages[-1] if self.messages else None

    def add_message(self, message: Message) -> None:
        """Add a message to the session."""
        self.messages.append(message)
        self.touch()

    def add_user_message(self, text: str) -> Message:
        """Add a user message to the session."""
        message = Message.from_text(MessageRole.USER, text)
        self.add_message(message)
        return message

    def add_assistant_message(self, text: str) -> Message:
        """Add an assistant message to the session."""
        message = Message.from_text(MessageRole.ASSISTANT, text)
        self.add_message(message)
        return message

    def add_system_message(self, text: str) -> Message:
        """Add a system message to the session."""
        message = Message.from_text(MessageRole.SYSTEM, text)
        self.messages.insert(0, message)  # System message goes first
        self.touch()
        return message

    def clear_messages(self) -> None:
        """Clear all messages from the session."""
        self.messages.clear()
        self.touch()

    def set_status(self, status: SessionStatus) -> None:
        """Set the session status."""
        self.status = status
        self.touch()

    def to_openai_messages(self) -> list[dict[str, Any]]:
        """Convert messages to OpenAI format."""
        messages = []
        if self.system_prompt:
            messages.append({"role": "system", "content": self.system_prompt})
        messages.extend(msg.to_openai_format() for msg in self.messages)
        return messages

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status.value,
            "message_count": self.message_count,
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class SessionSummary:
    """Summary of a session for listing."""

    id: str
    title: str
    status: SessionStatus
    message_count: int
    provider_id: str | None
    model_id: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_session(cls, session: Session) -> "SessionSummary":
        """Create a summary from a session."""
        return cls(
            id=session.id,
            title=session.title,
            status=session.status,
            message_count=session.message_count,
            provider_id=session.provider_id,
            model_id=session.model_id,
            created_at=session.created_at,
            updated_at=session.updated_at,
        )
