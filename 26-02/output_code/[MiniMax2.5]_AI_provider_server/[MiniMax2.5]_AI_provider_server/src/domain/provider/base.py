from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class AuthType(Enum):
    API_KEY = "api_key"
    OAUTH = "oauth"
    DEVICE_CODE = "device_code"
    WEB_AUTHENTICATION = "web_authentication"
    BEARER_TOKEN = "bearer_token"
    BASIC_AUTH = "basic_auth"


class ProviderCapability(Enum):
    TEXT = "text"
    VISION = "vision"
    AUDIO = "audio"
    VIDEO = "video"
    TOOL_CALL = "tool_call"
    REASONING = "reasoning"
    STREAMING = "streaming"
    FUNCTION_CALL = "function_call"
    EMBEDDINGS = "embeddings"


@dataclass
class ProviderConfig:
    name: str
    base_url: str
    auth_type: AuthType
    api_key: str | None = None
    organization: str | None = None
    project: str | None = None
    timeout: float = 120.0
    max_retries: int = 3
    headers: dict[str, str] = field(default_factory=dict)
    custom_endpoints: dict[str, str] = field(default_factory=dict)


@dataclass
class ModelInfo:
    id: str
    name: str
    provider_id: str
    context_length: int = 8192
    is_free: bool = False
    input_cost: float = 0.0
    output_cost: float = 0.0
    capabilities: list[ProviderCapability] = field(default_factory=list)
    status: str = "active"
    deprecated: bool = False
    deprecation_date: str | None = None
    raw_data: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "provider_id": self.provider_id,
            "context_length": self.context_length,
            "is_free": self.is_free,
            "input_cost": self.input_cost,
            "output_cost": self.output_cost,
            "capabilities": [c.value for c in self.capabilities],
            "status": self.status,
            "deprecated": self.deprecated,
            "deprecation_date": self.deprecation_date,
        }


class BaseProvider(ABC):
    def __init__(self, config: ProviderConfig):
        self.config = config
        self._client: Any = None

    @property
    @abstractmethod
    def provider_id(self) -> str:
        pass

    @property
    @abstractmethod
    def provider_name(self) -> str:
        pass

    @abstractmethod
    async def initialize(self) -> None:
        pass

    @abstractmethod
    async def close(self) -> None:
        pass

    @abstractmethod
    async def list_models(self) -> list[ModelInfo]:
        pass

    @abstractmethod
    async def chat_completions(
        self,
        model: str,
        messages: list[dict[str, Any]],
        **kwargs: Any
    ) -> dict[str, Any] | Any:
        pass

    @abstractmethod
    def get_capabilities(self) -> list[ProviderCapability]:
        pass

    def validate_config(self) -> bool:
        if self.config.auth_type == AuthType.API_KEY and not self.config.api_key:
            return False
        return True
