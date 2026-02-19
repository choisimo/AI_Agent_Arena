from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


AuthType = Literal["none", "api_key", "device_code", "web_auth"]
ModelSourceType = Literal["provider_endpoint", "http_json", "static"]
ProviderKind = Literal["openai-compatible"]


class ProviderAuthConfig(BaseModel):
    type: AuthType = "none"
    header_name: str = "Authorization"
    scheme: str | None = "Bearer"

    # api_key auth
    api_key_env: str | None = None

    # device code auth
    device_code_env: str | None = None
    device_code_header: str = "X-Device-Code"

    # web auth auth
    access_token_env: str | None = None
    cookie_name: str | None = None

    # optional query string auth
    query_param_name: str | None = None

    @field_validator("header_name", "device_code_header")
    @classmethod
    def _require_non_empty_header(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Header names cannot be empty")
        return cleaned


class ProviderTopology(BaseModel):
    zone: str = "default"
    priority: int = 100
    weight: int = 1
    max_concurrency: int = 10
    tags: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)

    @field_validator("zone")
    @classmethod
    def _normalize_zone(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned:
            raise ValueError("Topology zone cannot be empty")
        return cleaned


class ModelsSourceConfig(BaseModel):
    type: ModelSourceType = "provider_endpoint"
    url: str | None = None
    provider_key: str | None = None
    cache_ttl_seconds: int | None = None
    static_payload: dict[str, Any] | None = None


class ProviderConnectionConfig(BaseModel):
    id: str
    enabled: bool = True
    kind: ProviderKind = "openai-compatible"
    display_name: str | None = None

    base_url: str
    chat_path: str = "/chat/completions"
    models_path: str = "/models"
    request_timeout_seconds: float | None = None

    auth: ProviderAuthConfig = Field(default_factory=ProviderAuthConfig)
    topology: ProviderTopology = Field(default_factory=ProviderTopology)
    models_source: ModelsSourceConfig = Field(default_factory=ModelsSourceConfig)
    extra_headers: dict[str, str] = Field(default_factory=dict)

    @field_validator("id")
    @classmethod
    def _normalize_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Provider id cannot be empty")
        return cleaned

    @field_validator("base_url")
    @classmethod
    def _normalize_base_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith("http://") and not cleaned.startswith("https://"):
            raise ValueError("Provider base_url must start with http:// or https://")
        return cleaned


class ProviderRegistry(BaseModel):
    version: str = "1"
    metadata: dict[str, Any] = Field(default_factory=dict)
    providers: list[ProviderConnectionConfig] = Field(default_factory=list)

    @field_validator("providers")
    @classmethod
    def _validate_unique_provider_ids(
        cls,
        providers: list[ProviderConnectionConfig],
    ) -> list[ProviderConnectionConfig]:
        ids: set[str] = set()
        for provider in providers:
            if provider.id in ids:
                raise ValueError(f"Duplicate provider id detected: {provider.id}")
            ids.add(provider.id)
        return providers


class ProviderModel(BaseModel):
    id: str
    provider_id: str
    name: str
    status: str = "active"
    deprecated: bool = False
    context_length: int | None = None
    input_cost: float | None = None
    output_cost: float | None = None
    capabilities: dict[str, bool] = Field(default_factory=dict)
    raw: dict[str, Any] = Field(default_factory=dict)

    @property
    def full_id(self) -> str:
        return f"{self.provider_id}/{self.id}"

    def to_openai_model(self) -> dict[str, Any]:
        return {
            "id": self.full_id,
            "object": "model",
            "created": int(datetime.now(tz=UTC).timestamp()),
            "owned_by": self.provider_id,
            "permission": [],
            "root": self.id,
            "parent": None,
        }


class ModelCatalogSnapshot(BaseModel):
    refreshed_at: datetime = Field(default_factory=lambda: datetime.now(tz=UTC))
    models: dict[str, ProviderModel] = Field(default_factory=dict)
    source_errors: dict[str, str] = Field(default_factory=dict)

    def all_models(self) -> dict[str, ProviderModel]:
        return self.models

    def active_models(self, include_deprecated: bool = False) -> dict[str, ProviderModel]:
        if include_deprecated:
            return self.models
        return {
            key: model
            for key, model in self.models.items()
            if model.status != "deprecated" and not model.deprecated
        }


class TopologyValidationIssue(BaseModel):
    provider_id: str
    message: str
    severity: Literal["error", "warning"] = "error"


class TopologyValidationReport(BaseModel):
    valid: bool
    issues: list[TopologyValidationIssue] = Field(default_factory=list)
