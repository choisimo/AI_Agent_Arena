"""Application settings using pydantic-settings for type-safe configuration."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ServerSettings(BaseSettings):
    """Server configuration settings."""

    model_config = SettingsConfigDict(env_prefix="SERVER_", env_file=".env", extra="ignore")

    host: str = "0.0.0.0"
    port: int = 8080
    debug: bool = False
    workers: int = 1


class AuthSettings(BaseSettings):
    """Authentication configuration settings."""

    model_config = SettingsConfigDict(env_prefix="AUTH_", env_file=".env", extra="ignore")

    mode: Literal["none", "api_key", "device_code", "web_auth"] = "none"
    api_key_header: str = "X-API-Key"
    master_key: str | None = None
    device_code_client_id: str | None = None
    device_code_scope: str | None = None
    web_redirect_uri: str | None = None
    web_client_id: str | None = None


class RedisSettings(BaseSettings):
    """Redis configuration for distributed caching."""

    model_config = SettingsConfigDict(env_prefix="REDIS_", env_file=".env", extra="ignore")

    enabled: bool = False
    url: str = "redis://localhost:6379"
    prefix: str = "ai_provider:"


class VectorDBSettings(BaseSettings):
    """Vector database configuration."""

    model_config = SettingsConfigDict(env_prefix="VECTOR_DB_", env_file=".env", extra="ignore")

    enabled: bool = False
    type: Literal["chromadb", "qdrant", "pinecone"] = "chromadb"
    path: str = "./data/vectordb"
    collection: str = "embeddings"


class MCPSettings(BaseSettings):
    """MCP server configuration."""

    model_config = SettingsConfigDict(env_prefix="MCP_", env_file=".env", extra="ignore")

    enabled: bool = True
    server_name: str = "ai-provider-mcp"
    server_version: str = "1.0.0"


class LoggingSettings(BaseSettings):
    """Logging configuration."""

    model_config = SettingsConfigDict(env_prefix="LOG_", env_file=".env", extra="ignore")

    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    format: Literal["json", "text"] = "json"
    file: str | None = None


class RateLimitSettings(BaseSettings):
    """Rate limiting configuration."""

    model_config = SettingsConfigDict(env_prefix="RATE_LIMIT_", env_file=".env", extra="ignore")

    enabled: bool = True
    rpm: int = 60
    tpm: int = 100000


class ProviderSettings(BaseSettings):
    """Provider configuration settings."""

    model_config = SettingsConfigDict(env_prefix="PROVIDER_", env_file=".env", extra="ignore")

    # OpenAI
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"

    # Anthropic
    anthropic_api_key: str | None = None
    anthropic_base_url: str = "https://api.anthropic.com/v1"

    # GitHub Copilot
    copilot_token: str | None = None
    copilot_base_url: str = "https://api.githubcopilot.com"

    # OpenCode Zen
    opencode_base_url: str = "https://opencode.ai/zen/v1"
    opencode_api_key: str = "public"


class ModelRegistrySettings(BaseSettings):
    """Model registry configuration."""

    model_config = SettingsConfigDict(env_prefix="MODEL_", env_file=".env", extra="ignore")

    refresh_interval: int = 3600
    auto_refresh: bool = True
    models_dev_url: str = "https://models.dev/api.json"


class Settings(BaseSettings):
    """Root application settings."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Default providers priority
    default_providers: list[str] = Field(
        default=["github-copilot", "opencode", "anthropic", "openai"],
        alias="DEFAULT_PROVIDERS",
    )

    # Nested settings
    server: ServerSettings = Field(default_factory=ServerSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    vectordb: VectorDBSettings = Field(default_factory=VectorDBSettings)
    mcp: MCPSettings = Field(default_factory=MCPSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    rate_limit: RateLimitSettings = Field(default_factory=RateLimitSettings)
    provider: ProviderSettings = Field(default_factory=ProviderSettings)
    model_registry: ModelRegistrySettings = Field(default_factory=ModelRegistrySettings)

    @field_validator("default_providers", mode="before")
    @classmethod
    def parse_providers(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [p.strip() for p in v.split(",") if p.strip()]
        return v


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
