"""
Configuration management for AI Provider Server.
Uses Pydantic settings for environment variable validation and no hardcoded values.
"""

import os
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings


class ProviderConfig(BaseModel):
    """Configuration for an AI provider."""
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    device_code: Optional[str] = None
    auth_type: str = "api_key"  # api_key, device_code, web_auth, oauth
    enabled: bool = True
    models: List[str] = Field(default_factory=list)
    rate_limit: Optional[int] = None
    timeout: int = 30
    retries: int = 3
    topology_priority: int = 0  # For conflict resolution


class VectorDBConfig(BaseModel):
    """Configuration for Vector Database."""
    enabled: bool = False
    provider: str = "chromadb"  # chromadb, pinecone, weaviate, etc.
    host: Optional[str] = None
    port: Optional[int] = None
    api_key: Optional[str] = None
    collection: str = "ai_embeddings"


class MCPConfig(BaseModel):
    """Configuration for Model Context Protocol."""
    enabled: bool = True
    http_path: str = "/mcp"
    websocket_path: str = "/mcp/ws"
    allowed_origins: List[str] = Field(default_factory=lambda: ["*"])
    max_connections: int = 100


class RedisConfig(BaseModel):
    """Configuration for Redis."""
    enabled: bool = True
    host: str = "localhost"
    port: int = 6379
    password: Optional[str] = None
    db: int = 0
    key_prefix: str = "ai_provider:"
    ttl_seconds: int = 3600  # 1 hour default


class AuthConfig(BaseModel):
    """Authentication configuration."""
    enabled: bool = True
    jwt_secret: str = Field(default_factory=lambda: os.urandom(32).hex())
    jwt_algorithm: str = "HS256"
    jwt_expiration_hours: int = 24
    api_keys: List[str] = Field(default_factory=list)
    admin_master_key: Optional[str] = None
    oauth_providers: Dict[str, Dict[str, Any]] = Field(default_factory=dict)


class Settings(BaseSettings):
    """Main application settings."""

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False
    environment: str = "development"

    # CORS
    cors_origins: List[str] = Field(default_factory=lambda: ["*"])

    # Database
    redis: RedisConfig = Field(default_factory=RedisConfig)
    redis_enabled: bool = Field(default=True, alias="REDIS_ENABLED")

    vector_db: VectorDBConfig = Field(default_factory=VectorDBConfig)
    vector_db_enabled: bool = Field(default=False, alias="VECTOR_DB_ENABLED")

    # Providers
    providers: Dict[str, ProviderConfig] = Field(default_factory=dict)

    # MCP
    mcp: MCPConfig = Field(default_factory=MCPConfig)
    mcp_enabled: bool = Field(default=True, alias="MCP_ENABLED")

    # Authentication
    auth: AuthConfig = Field(default_factory=AuthConfig)

    # Features
    chat_ui_enabled: bool = False
    streaming_enabled: bool = True
    model_auto_update_enabled: bool = True
    model_update_interval_hours: int = 24

    # System
    system_prompt: Optional[str] = None
    max_concurrent_requests: int = 100
    request_timeout_seconds: int = 60

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        env_prefix = "AI_PROVIDER_"
        case_sensitive = False

    @model_validator(mode='after')
    def validate_providers(self) -> 'Settings':
        """Validate provider configurations."""
        if not self.providers:
            # Set default providers if none configured
            self.providers = {
                "openai": ProviderConfig(
                    api_key=os.getenv("OPENAI_API_KEY"),
                    models=["gpt-4", "gpt-3.5-turbo"],
                    topology_priority=1,
                ),
                "anthropic": ProviderConfig(
                    api_key=os.getenv("ANTHROPIC_API_KEY"),
                    models=["claude-3-opus", "claude-3-sonnet"],
                    topology_priority=2,
                ),
                "google": ProviderConfig(
                    api_key=os.getenv("GOOGLE_API_KEY"),
                    models=["gemini-pro"],
                    topology_priority=3,
                ),
            }

        # Validate provider topology (no conflicts)
        priorities = {}
        for name, config in self.providers.items():
            if config.topology_priority in priorities:
                raise ValueError(f"Provider topology conflict: {name} and {priorities[config.topology_priority]} both have priority {config.topology_priority}")
            priorities[config.topology_priority] = name

        return self

    @property
    def enabled_providers(self) -> Dict[str, ProviderConfig]:
        """Get only enabled providers."""
        return {name: config for name, config in self.providers.items() if config.enabled}


# Global settings instance
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Get the global settings instance."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reload_settings() -> Settings:
    """Reload settings from environment."""
    global _settings
    _settings = Settings()
    return _settings
