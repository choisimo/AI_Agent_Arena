from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from app.domain.enums import AuthType, ModelStatus, ProviderStatus


@dataclass
class ModelInfo:
    """Domain entity representing an AI model."""

    id: str
    name: str
    provider_id: str
    context_length: int = 8192
    is_free: bool = False
    input_cost: float = 0.0
    output_cost: float = 0.0
    capabilities: dict[str, bool] = field(default_factory=dict)
    status: ModelStatus = ModelStatus.ACTIVE
    raw_data: dict[str, Any] = field(default_factory=dict)

    @property
    def is_deprecated(self) -> bool:
        return self.status == ModelStatus.DEPRECATED

    @property
    def is_available(self) -> bool:
        return self.status in (ModelStatus.ACTIVE, ModelStatus.PREVIEW)

    @property
    def qualified_id(self) -> str:
        return f"{self.provider_id}/{self.id}"

    def to_openai_model(self) -> dict[str, Any]:
        return {
            "id": self.qualified_id,
            "object": "model",
            "created": int(time.time()),
            "owned_by": self.provider_id,
            "permission": [],
            "root": self.id,
            "parent": None,
        }


@dataclass
class ProviderConfig:
    """Domain entity representing an AI provider configuration.

    Each provider has a unique namespace to prevent topology conflicts.
    """

    id: str
    name: str
    auth_type: AuthType = AuthType.NONE
    status: ProviderStatus = ProviderStatus.ACTIVE
    base_url: str = ""
    api_key: str = ""
    priority: int = 0
    models: dict[str, ModelInfo] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_active(self) -> bool:
        return self.status == ProviderStatus.ACTIVE

    @property
    def requires_auth(self) -> bool:
        return self.auth_type not in (AuthType.NONE, AuthType.PUBLIC)


@dataclass
class SessionEntity:
    """Domain entity representing a chat session."""

    id: str
    title: str = "New Session"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    provider_id: str | None = None
    model_id: str | None = None
    message_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ApiKeyEntity:
    """Domain entity representing an API key."""

    id: str
    key_hash: str
    name: str = ""
    created_at: float = field(default_factory=time.time)
    rate_limit_rpm: int = 60
    rate_limit_tpm: int = 100000
    rate_limit_rpd: int = 10000
    is_active: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ChatResult:
    """Domain entity representing a chat response."""

    session_id: str
    session_created: bool
    response_text: str
    message_id: str | None = None
    provider_name: str = ""
    system_prompt_injected: bool = False
    original_session_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
