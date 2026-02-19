"""
Centralized settings via pydantic-settings.
All configuration is read from environment variables (or .env file).
No hardcoded secrets or URLs.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ServerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", env_file=".env", extra="ignore")

    host: str = Field("0.0.0.0", alias="HOST")
    port: int = Field(8080, alias="PORT")
    debug: bool = Field(False, alias="DEBUG")
    log_level: str = Field("INFO", alias="LOG_LEVEL")
    log_format: Literal["json", "console"] = Field("json", alias="LOG_FORMAT")


class OpenCodeSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OPENCODE_", env_file=".env", extra="ignore")

    base_url: str = Field("http://noaicode:7012")
    timeout: int = Field(120)
    connect_timeout: int = Field(10)


class ZenSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ZEN_", env_file=".env", extra="ignore")

    api_base: str = Field("https://opencode.ai/zen/v1")
    api_key: str = Field("public")
    timeout: int = Field(120)


class CopilotSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COPILOT_", env_file=".env", extra="ignore")

    token: str | None = Field(None)
    api_base: str = Field("https://api.githubcopilot.com")


class OpenAISettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OPENAI_", env_file=".env", extra="ignore")

    api_key: str | None = Field(None)
    api_base: str = Field("https://api.openai.com/v1")
    org_id: str | None = Field(None)


class AnthropicSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ANTHROPIC_", env_file=".env", extra="ignore")

    api_key: str | None = Field(None)
    api_base: str = Field("https://api.anthropic.com")


class GoogleSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GOOGLE_", env_file=".env", extra="ignore")

    api_key: str | None = Field(None)
    api_base: str = Field("https://generativelanguage.googleapis.com/v1beta")


class MistralSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MISTRAL_", env_file=".env", extra="ignore")

    api_key: str | None = Field(None)
    api_base: str = Field("https://api.mistral.ai/v1")


class CustomProviderSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CUSTOM_", env_file=".env", extra="ignore")

    provider_name: str | None = Field(None)
    api_base: str | None = Field(None)
    api_key: str | None = Field(None)


class ProviderTopologySettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PROVIDER_", env_file=".env", extra="ignore")

    chain: str = Field("opencode,zen,openai,anthropic,google,mistral,custom")
    fallback_on: str = Field("auth_error,rate_limit,connection_error")

    @property
    def chain_list(self) -> list[str]:
        return [p.strip() for p in self.chain.split(",") if p.strip()]

    @property
    def fallback_triggers(self) -> set[str]:
        return {e.strip() for e in self.fallback_on.split(",") if e.strip()}


class ModelRegistrySettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MODELS_", env_file=".env", extra="ignore")

    dev_url: str = Field("https://models.dev/api.json")
    cache_ttl: int = Field(3600)


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", env_file=".env", extra="ignore")

    auth_enabled: bool = Field(False, alias="AUTH_ENABLED")
    admin_master_key: str | None = Field(None, alias="ADMIN_MASTER_KEY")
    key_hash_algorithm: str = Field("sha256", alias="KEY_HASH_ALGORITHM")
    default_rpm: int = Field(60, alias="DEFAULT_RPM")
    default_tpm: int = Field(100000, alias="DEFAULT_TPM")
    default_rpd: int = Field(10000, alias="DEFAULT_RPD")


class StorageSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="STORAGE_", env_file=".env", extra="ignore")

    type: Literal["json", "redis"] = Field("json")
    path: str = Field("./data")


class RedisSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="REDIS_", env_file=".env", extra="ignore")

    enabled: bool = Field(False)
    url: str = Field("redis://localhost:6379")
    password: str | None = Field(None)
    db: int = Field(0)


class McpSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MCP_", env_file=".env", extra="ignore")

    enabled: bool = Field(True)
    http_path: str = Field("/mcp")
    server_name: str = Field("ai-provider-mcp")
    server_version: str = Field("1.0.0")


class VectorDbSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VECTOR_DB_", env_file=".env", extra="ignore")

    enabled: bool = Field(False)
    type: str | None = Field(None)
    url: str | None = Field(None)
    api_key: str | None = Field(None)
    collection: str = Field("ai_provider")


class FeatureSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ENABLE_", env_file=".env", extra="ignore")

    chat_ui: bool = Field(False)
    swagger: bool = Field(True)
    metrics: bool = Field(False)


class Settings(BaseSettings):
    """
    Root settings object. Composes all sub-settings.
    Reads from environment variables and optional .env file.
    """
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    system_prompt: str = Field("", alias="SYSTEM_PROMPT")

    server: ServerSettings = Field(default_factory=ServerSettings)
    opencode: OpenCodeSettings = Field(default_factory=OpenCodeSettings)
    zen: ZenSettings = Field(default_factory=ZenSettings)
    copilot: CopilotSettings = Field(default_factory=CopilotSettings)
    openai: OpenAISettings = Field(default_factory=OpenAISettings)
    anthropic: AnthropicSettings = Field(default_factory=AnthropicSettings)
    google: GoogleSettings = Field(default_factory=GoogleSettings)
    mistral: MistralSettings = Field(default_factory=MistralSettings)
    custom_provider: CustomProviderSettings = Field(default_factory=CustomProviderSettings)
    provider_topology: ProviderTopologySettings = Field(default_factory=ProviderTopologySettings)
    model_registry: ModelRegistrySettings = Field(default_factory=ModelRegistrySettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    mcp: McpSettings = Field(default_factory=McpSettings)
    vector_db: VectorDbSettings = Field(default_factory=VectorDbSettings)
    features: FeatureSettings = Field(default_factory=FeatureSettings)

    @model_validator(mode="after")
    def validate_auth_config(self) -> "Settings":
        if self.auth.auth_enabled and not self.auth.admin_master_key:
            import warnings
            warnings.warn(
                "AUTH_ENABLED=true but ADMIN_MASTER_KEY is not set. "
                "Admin endpoints will be inaccessible.",
                stacklevel=2,
            )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
