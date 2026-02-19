"""
Domain models for AI Provider Server.
Core business entities with business logic.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any, Union
from pydantic import BaseModel, Field
from enum import Enum


class MessageRole(str, Enum):
    """Message roles in a conversation."""
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class Message(BaseModel):
    """A message in a conversation."""
    id: str
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "id": self.id,
            "role": self.role.value,
            "content": self.content,
            "timestamp": self.timestamp.isoformat(),
            "metadata": self.metadata,
        }


class ModelStatus(str, Enum):
    """Model availability status."""
    AVAILABLE = "available"
    DEPRECATED = "deprecated"
    UNAVAILABLE = "unavailable"


class Model(BaseModel):
    """AI model information."""
    id: str
    name: str
    provider: str
    status: ModelStatus = ModelStatus.AVAILABLE
    context_window: Optional[int] = None
    max_tokens: Optional[int] = None
    input_cost_per_token: Optional[float] = None
    output_cost_per_token: Optional[float] = None
    capabilities: List[str] = Field(default_factory=list)  # streaming, function_calling, etc.
    metadata: Dict[str, Any] = Field(default_factory=dict)
    last_updated: datetime = Field(default_factory=datetime.utcnow)

    def is_available(self) -> bool:
        """Check if model is available."""
        return self.status == ModelStatus.AVAILABLE

    def supports_streaming(self) -> bool:
        """Check if model supports streaming."""
        return "streaming" in self.capabilities

    def supports_function_calling(self) -> bool:
        """Check if model supports function calling."""
        return "function_calling" in self.capabilities

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "id": self.id,
            "name": self.name,
            "provider": self.provider,
            "status": self.status.value,
            "context_window": self.context_window,
            "max_tokens": self.max_tokens,
            "input_cost_per_token": self.input_cost_per_token,
            "output_cost_per_token": self.output_cost_per_token,
            "capabilities": self.capabilities,
            "metadata": self.metadata,
            "last_updated": self.last_updated.isoformat(),
        }


class ProviderType(str, Enum):
    """Types of AI providers."""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    GITHUB_COPILOT = "github_copilot"
    OLLAMA = "ollama"
    CUSTOM = "custom"


class AuthType(str, Enum):
    """Authentication types for providers."""
    API_KEY = "api_key"
    DEVICE_CODE = "device_code"
    WEB_AUTH = "web_auth"
    OAUTH = "oauth"


class Provider(BaseModel):
    """AI provider configuration and state."""
    id: str
    name: str
    type: ProviderType
    auth_type: AuthType
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    device_code: Optional[str] = None
    enabled: bool = True
    models: List[str] = Field(default_factory=list)
    topology_priority: int = 0
    rate_limit: Optional[int] = None
    timeout: int = 30
    retries: int = 3
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def is_authenticated(self) -> bool:
        """Check if provider has valid authentication."""
        if self.auth_type == AuthType.API_KEY:
            return bool(self.api_key)
        elif self.auth_type == AuthType.DEVICE_CODE:
            return bool(self.device_code)
        elif self.auth_type == AuthType.WEB_AUTH:
            return bool(self.api_key)  # Web auth typically uses tokens
        elif self.auth_type == AuthType.OAUTH:
            return bool(self.api_key)  # OAuth uses access tokens
        return False

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation (without sensitive data)."""
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type.value,
            "auth_type": self.auth_type.value,
            "base_url": self.base_url,
            "enabled": self.enabled,
            "models": self.models,
            "topology_priority": self.topology_priority,
            "rate_limit": self.rate_limit,
            "timeout": self.timeout,
            "retries": self.retries,
            "metadata": self.metadata,
            "authenticated": self.is_authenticated(),
        }


class SessionStatus(str, Enum):
    """Session status."""
    ACTIVE = "active"
    COMPLETED = "completed"
    ABORTED = "aborted"


class Session(BaseModel):
    """Chat session."""
    id: str
    title: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    status: SessionStatus = SessionStatus.ACTIVE
    messages: List[Message] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    provider: Optional[str] = None
    model: Optional[str] = None

    def add_message(self, message: Message) -> None:
        """Add a message to the session."""
        self.messages.append(message)
        self.updated_at = datetime.utcnow()

    def get_recent_messages(self, limit: int = 50) -> List[Message]:
        """Get recent messages."""
        return self.messages[-limit:] if limit > 0 else self.messages

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "id": self.id,
            "title": self.title,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "status": self.status.value,
            "message_count": len(self.messages),
            "provider": self.provider,
            "model": self.model,
            "metadata": self.metadata,
        }


class ChatRequest(BaseModel):
    """Request for chat completion."""
    messages: List[Dict[str, Any]]
    model: Optional[str] = None
    provider: Optional[str] = None
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    stream: bool = False
    system_prompt: Optional[str] = None
    session_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def to_messages(self) -> List[Message]:
        """Convert to Message objects."""
        return [
            Message(
                id=f"msg_{i}",
                role=MessageRole(msg["role"]),
                content=msg["content"],
                metadata=msg.get("metadata", {}),
            )
            for i, msg in enumerate(self.messages)
        ]


class ChatResponse(BaseModel):
    """Response from chat completion."""
    message: Message
    model: str
    provider: str
    usage: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "message": self.message.to_dict(),
            "model": self.model,
            "provider": self.provider,
            "usage": self.usage,
            "metadata": self.metadata,
        }
