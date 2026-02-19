"""
Domain Models

Core domain entities representing the business logic of AI provider management.
These models are provider-agnostic and support multiple provider topologies.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from datetime import datetime
from enum import Enum
import time


class ModelStatus(Enum):
    """Model availability status"""
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    BETA = "beta"
    UNAVAILABLE = "unavailable"
    COMING_SOON = "coming_soon"


class ProviderStatus(Enum):
    """Provider connection status"""
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"
    AUTH_REQUIRED = "auth_required"
    RATE_LIMITED = "rate_limited"


@dataclass
class ModelCapabilities:
    """Model capabilities and features"""
    text: bool = True
    vision: bool = False
    audio: bool = False
    video: bool = False
    tool_call: bool = False
    reasoning: bool = False
    streaming: bool = True
    json_mode: bool = False
    function_calling: bool = False
    code_interpreter: bool = False
    
    def to_dict(self) -> Dict[str, bool]:
        return {
            "text": self.text,
            "vision": self.vision,
            "audio": self.audio,
            "video": self.video,
            "tool_call": self.tool_call,
            "reasoning": self.reasoning,
            "streaming": self.streaming,
            "json_mode": self.json_mode,
            "function_calling": self.function_calling,
            "code_interpreter": self.code_interpreter,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ModelCapabilities":
        return cls(**{k: v for k, v in data.items() if hasattr(cls, k)})


@dataclass
class ModelPricing:
    """Model pricing information"""
    input_cost: float = 0.0  # per 1K tokens
    output_cost: float = 0.0  # per 1K tokens
    input_cost_unit: str = "per_1k_tokens"
    output_cost_unit: str = "per_1k_tokens"
    currency: str = "USD"
    
    @property
    def is_free(self) -> bool:
        return self.input_cost == 0 and self.output_cost == 0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "input_cost": self.input_cost,
            "output_cost": self.output_cost,
            "input_cost_unit": self.input_cost_unit,
            "output_cost_unit": self.output_cost_unit,
            "currency": self.currency,
            "is_free": self.is_free,
        }


@dataclass
class AIModel:
    """AI Model entity"""
    id: str
    name: str
    provider_id: str
    context_length: int = 8192
    max_output_tokens: int = 4096
    capabilities: ModelCapabilities = field(default_factory=ModelCapabilities)
    pricing: ModelPricing = field(default_factory=ModelPricing)
    status: ModelStatus = ModelStatus.ACTIVE
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    raw_data: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
        if self.updated_at is None:
            self.updated_at = datetime.utcnow()
    
    @property
    def full_id(self) -> str:
        """Full model ID including provider"""
        return f"{self.provider_id}/{self.id}"
    
    @property
    def is_available(self) -> bool:
        """Check if model is available for use"""
        return self.status in [ModelStatus.ACTIVE, ModelStatus.BETA]
    
    @property
    def is_deprecated(self) -> bool:
        """Check if model is deprecated"""
        return self.status == ModelStatus.DEPRECATED
    
    def to_openai_format(self) -> Dict[str, Any]:
        """Convert to OpenAI-compatible model format"""
        return {
            "id": self.full_id,
            "object": "model",
            "created": int(self.created_at.timestamp()) if self.created_at else int(time.time()),
            "owned_by": self.provider_id,
            "permission": [],
            "root": self.id,
            "parent": None,
        }
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation"""
        return {
            "id": self.id,
            "name": self.name,
            "provider_id": self.provider_id,
            "full_id": self.full_id,
            "context_length": self.context_length,
            "max_output_tokens": self.max_output_tokens,
            "capabilities": self.capabilities.to_dict(),
            "pricing": self.pricing.to_dict(),
            "status": self.status.value,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AIModel":
        """Create from dictionary"""
        return cls(
            id=data["id"],
            name=data.get("name", data["id"]),
            provider_id=data["provider_id"],
            context_length=data.get("context_length", 8192),
            max_output_tokens=data.get("max_output_tokens", 4096),
            capabilities=ModelCapabilities.from_dict(data.get("capabilities", {})),
            pricing=ModelPricing(**data.get("pricing", {})),
            status=ModelStatus(data.get("status", "active")),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
            updated_at=datetime.fromisoformat(data["updated_at"]) if data.get("updated_at") else None,
            raw_data=data.get("raw_data", {}),
        )


@dataclass
class ProviderTopology:
    """Provider topology to prevent conflicts and manage provider relationships"""
    id: str
    priority: int = 0
    fallback_chain: List[str] = field(default_factory=list)
    exclusive_models: List[str] = field(default_factory=list)
    shared_models: List[str] = field(default_factory=list)
    requires_auth: bool = True
    rate_limit_group: Optional[str] = None
    
    def can_handle_model(self, model_id: str) -> bool:
        """Check if this provider topology can handle a model"""
        return model_id in self.exclusive_models or model_id in self.shared_models


@dataclass
class AIProvider:
    """AI Provider entity"""
    id: str
    name: str
    base_url: str
    api_base: str = "/v1"
    status: ProviderStatus = ProviderStatus.DISCONNECTED
    models: Dict[str, AIModel] = field(default_factory=dict)
    topology: Optional[ProviderTopology] = None
    last_health_check: Optional[datetime] = None
    error_count: int = 0
    last_error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def is_connected(self) -> bool:
        """Check if provider is connected"""
        return self.status == ProviderStatus.CONNECTED
    
    @property
    def available_models(self) -> Dict[str, AIModel]:
        """Get only available (non-deprecated) models"""
        return {
            k: v for k, v in self.models.items()
            if v.is_available and not v.is_deprecated
        }
    
    @property
    def deprecated_models(self) -> Dict[str, AIModel]:
        """Get deprecated models"""
        return {
            k: v for k, v in self.models.items()
            if v.is_deprecated
        }
    
    def get_model(self, model_id: str) -> Optional[AIModel]:
        """Get a specific model by ID"""
        # Handle full_id format (provider_id/model_id)
        if "/" in model_id:
            parts = model_id.split("/", 1)
            if len(parts) == 2:
                _, model_id = parts
        return self.models.get(model_id)
    
    def update_model(self, model: AIModel) -> None:
        """Update or add a model"""
        model.updated_at = datetime.utcnow()
        self.models[model.id] = model
    
    def remove_deprecated_models(self) -> List[AIModel]:
        """Remove deprecated models and return the removed list"""
        removed = []
        to_remove = [
            k for k, v in self.models.items()
            if v.is_deprecated
        ]
        for model_id in to_remove:
            removed.append(self.models.pop(model_id))
        return removed
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation"""
        return {
            "id": self.id,
            "name": self.name,
            "base_url": self.base_url,
            "api_base": self.api_base,
            "status": self.status.value,
            "models_count": len(self.models),
            "available_models_count": len(self.available_models),
            "deprecated_models_count": len(self.deprecated_models),
            "last_health_check": self.last_health_check.isoformat() if self.last_health_check else None,
            "error_count": self.error_count,
            "last_error": self.last_error,
        }


@dataclass
class ChatMessage:
    """Chat message entity"""
    role: str  # system, user, assistant, tool
    content: str
    name: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_call_id: Optional[str] = None
    
    def to_openai_format(self) -> Dict[str, Any]:
        """Convert to OpenAI message format"""
        msg = {"role": self.role, "content": self.content}
        if self.name:
            msg["name"] = self.name
        if self.tool_calls:
            msg["tool_calls"] = self.tool_calls
        if self.tool_call_id:
            msg["tool_call_id"] = self.tool_call_id
        return msg
    
    @classmethod
    def from_openai_format(cls, data: Dict[str, Any]) -> "ChatMessage":
        """Create from OpenAI message format"""
        return cls(
            role=data.get("role", "user"),
            content=data.get("content", ""),
            name=data.get("name"),
            tool_calls=data.get("tool_calls"),
            tool_call_id=data.get("tool_call_id"),
        )


@dataclass
class ChatSession:
    """Chat session entity"""
    id: str
    title: Optional[str] = None
    messages: List[ChatMessage] = field(default_factory=list)
    model_id: Optional[str] = None
    provider_id: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
        if self.updated_at is None:
            self.updated_at = datetime.utcnow()
    
    def add_message(self, message: ChatMessage) -> None:
        """Add a message to the session"""
        self.messages.append(message)
        self.updated_at = datetime.utcnow()
    
    def get_context_messages(self, max_messages: int = 20) -> List[ChatMessage]:
        """Get recent messages for context"""
        return self.messages[-max_messages:] if len(self.messages) > max_messages else self.messages


@dataclass
class TokenUsage:
    """Token usage information"""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    
    def __post_init__(self):
        if self.total_tokens == 0:
            self.total_tokens = self.prompt_tokens + self.completion_tokens


@dataclass
class ChatResponse:
    """Chat response entity"""
    id: str
    session_id: str
    model_id: str
    provider_id: str
    content: str
    finish_reason: str = "stop"
    usage: TokenUsage = field(default_factory=TokenUsage)
    created_at: Optional[datetime] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
    
    def to_openai_format(self) -> Dict[str, Any]:
        """Convert to OpenAI chat completion format"""
        return {
            "id": self.id,
            "object": "chat.completion",
            "created": int(self.created_at.timestamp()) if self.created_at else int(time.time()),
            "model": f"{self.provider_id}/{self.model_id}",
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": self.content,
                },
                "finish_reason": self.finish_reason,
            }],
            "usage": {
                "prompt_tokens": self.usage.prompt_tokens,
                "completion_tokens": self.usage.completion_tokens,
                "total_tokens": self.usage.total_tokens,
            },
        }
