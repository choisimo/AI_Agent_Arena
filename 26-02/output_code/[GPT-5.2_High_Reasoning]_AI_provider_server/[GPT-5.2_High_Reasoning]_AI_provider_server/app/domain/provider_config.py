from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ProviderAuthConfig(BaseModel):
    type: Literal["api_key", "bearer_token", "device_code"]

    secret_key_ref: str | None = None

    device_authorization_endpoint: str | None = None
    token_endpoint: str | None = None
    client_id: str | None = None
    scopes: list[str] = Field(default_factory=list)


class ModelDiscoveryConfig(BaseModel):
    type: Literal["models_dev", "openai_models", "static"]

    provider_key: str | None = None
    allow_free_only: bool = False

    static_models: dict[str, dict] = Field(default_factory=dict)


class ProviderConfig(BaseModel):
    id: str
    type: Literal["openai_compatible"]
    base_url: str

    auth: ProviderAuthConfig
    model_discovery: ModelDiscoveryConfig

    enabled: bool = True


class ProvidersFileConfig(BaseModel):
    providers: list[ProviderConfig] = Field(default_factory=list)

    default_provider_order: list[str] = Field(default_factory=list)
