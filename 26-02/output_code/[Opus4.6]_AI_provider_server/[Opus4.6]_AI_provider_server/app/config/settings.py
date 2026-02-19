from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ServerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SERVER_", extra="ignore")

    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False
    workers: int = 1
    cors_origins: list[str] = Field(default_factory=lambda: ["*"])
    log_level: str = "info"


class ProviderOpenCodeSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OPENCODE_", extra="ignore")

    enabled: bool = True
    base_url: str = "http://noaicode:7012"
    timeout: int = 120
    connect_timeout: int = 30


class ProviderZenSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ZEN_", extra="ignore")

    enabled: bool = True
    api_base: str = "https://opencode.ai/zen/v1"
    api_key: str = "public"
    free_only: bool = True


class ProviderCopilotSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COPILOT_", extra="ignore")

    enabled: bool = False
    auth_type: str = "device_code"
    client_id: str = ""
    token: str = ""


class ProviderGenericSettings(BaseSettings):
    """Generic OpenAI-compatible provider settings loaded from GENERIC_PROVIDER_ prefix."""

    model_config = SettingsConfigDict(env_prefix="GENERIC_PROVIDER_", extra="ignore")

    enabled: bool = False
    name: str = "generic"
    api_base: str = ""
    api_key: str = ""
    models: str = ""


class ModelRegistrySettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MODEL_REGISTRY_", extra="ignore")

    models_dev_url: str = "https://models.dev/api.json"
    cache_ttl: int = 3600
    auto_refresh: bool = True
    block_deprecated: bool = True


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AUTH_", extra="ignore")

    enabled: bool = False
    admin_master_key: str = ""
    hash_algorithm: str = "sha256"
    default_rpm: int = 60
    default_tpm: int = 100000
    default_rpd: int = 10000


class RedisSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="REDIS_", extra="ignore")

    enabled: bool = False
    url: str = "redis://localhost:6379"
    key_prefix: str = "ai_provider:"


class StorageSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="STORAGE_", extra="ignore")

    type: str = "json"
    path: str = "./data"


class MCPSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MCP_", extra="ignore")

    enabled: bool = False
    http_path: str = "/mcp"
    server_name: str = "ai-provider-mcp"
    server_version: str = "1.0.0"


class VectorDBSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VECTOR_DB_", extra="ignore")

    enabled: bool = False
    provider: str = "chroma"
    url: str = ""
    collection: str = "ai_provider"


class Settings(BaseSettings):
    """Root settings aggregating all sub-settings.

    All configuration is loaded from environment variables.
    No hardcoded secrets or provider-specific values exist here.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = Field(default="development", alias="NODE_ENV")
    system_prompt: str = Field(default="", alias="SYSTEM_PROMPT")
    enable_chat_ui: bool = Field(default=False, alias="ENABLE_CHAT_UI")

    server: ServerSettings = Field(default_factory=ServerSettings)
    opencode: ProviderOpenCodeSettings = Field(default_factory=ProviderOpenCodeSettings)
    zen: ProviderZenSettings = Field(default_factory=ProviderZenSettings)
    copilot: ProviderCopilotSettings = Field(default_factory=ProviderCopilotSettings)
    generic_provider: ProviderGenericSettings = Field(default_factory=ProviderGenericSettings)
    model_registry: ModelRegistrySettings = Field(default_factory=ModelRegistrySettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    mcp: MCPSettings = Field(default_factory=MCPSettings)
    vector_db: VectorDBSettings = Field(default_factory=VectorDBSettings)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def is_development(self) -> bool:
        return self.environment == "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()
