"""
Configuration Management System

Provides hierarchical configuration with environment variable support,
validation, and provider topology management.
"""

import os
import secrets
from functools import lru_cache
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseConfig(BaseModel):
    """Database configuration settings."""
    url: str = Field(default="postgresql://user:pass@localhost/ai_provider")
    pool_size: int = Field(default=10, ge=1, le=100)
    max_overflow: int = Field(default=20, ge=1, le=100)
    pool_timeout: int = Field(default=30, ge=1)
    pool_recycle: int = Field(default=3600, ge=1)


class RedisConfig(BaseModel):
    """Redis configuration settings."""
    url: str = Field(default="redis://localhost:6379/0")
    max_connections: int = Field(default=20, ge=1, le=100)
    retry_on_timeout: bool = Field(default=True)
    socket_timeout: int = Field(default=5, ge=1)


class SecurityConfig(BaseModel):
    """Security configuration settings."""
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    algorithm: str = Field(default="HS256")
    access_token_expire_minutes: int = Field(default=30, ge=1)
    api_key_header: str = Field(default="X-API-Key")
    enable_auth: bool = Field(default=True)


class LoggingConfig(BaseModel):
    """Logging configuration settings."""
    level: str = Field(default="INFO")
    format: str = Field(default="json")
    enable_structured: bool = Field(default=True)


class MetricsConfig(BaseModel):
    """Metrics and monitoring configuration."""
    enable_metrics: bool = Field(default=True)
    metrics_port: int = Field(default=9090, ge=1, le=65535)
    health_check_interval: int = Field(default=30, ge=1)


class ProviderConfig(BaseModel):
    """Individual provider configuration."""
    name: str
    type: str  # "openai", "anthropic", "google", "custom"
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    models_url: Optional[str] = None
    timeout: int = Field(default=120, ge=1)
    max_retries: int = Field(default=3, ge=0)
    rate_limit: Optional[Dict[str, Any]] = None
    auth_type: str = Field(default="api_key")  # "api_key", "oauth", "device_code"
    enabled: bool = Field(default=True)
    priority: int = Field(default=100, ge=1, le=1000)
    capabilities: List[str] = Field(default_factory=lambda: ["chat", "embeddings"])
    
    @validator('auth_type')
    def validate_auth_type(cls, v):
        allowed = ['api_key', 'oauth', 'device_code', 'bearer_token', 'basic_auth']
        if v not in allowed:
            raise ValueError(f'auth_type must be one of {allowed}')
        return v


class ModelConfig(BaseModel):
    """Model configuration and metadata."""
    id: str
    name: str
    provider: str
    context_length: int = Field(ge=1)
    max_tokens: Optional[int] = Field(default=None, ge=1)
    input_cost: float = Field(default=0.0, ge=0)
    output_cost: float = Field(default=0.0, ge=0)
    capabilities: List[str] = Field(default_factory=list)
    status: str = Field(default="active")
    deprecated: bool = Field(default=False)
    deprecation_date: Optional[str] = None
    replacement_model: Optional[str] = None


class MCPConfig(BaseModel):
    """MCP (Model Context Protocol) configuration."""
    enabled: bool = Field(default=False)
    server_timeout: int = Field(default=30, ge=1)
    max_concurrent_requests: int = Field(default=10, ge=1)
    transport_type: str = Field(default="stdio")  # "stdio", "http"
    server_configs: Dict[str, Any] = Field(default_factory=dict)


class VectorDBConfig(BaseModel):
    """Vector database configuration."""
    enabled: bool = Field(default=False)
    provider: str = Field(default="chromadb")  # "chromadb", "pinecone", "weaviate", "qdrant"
    url: Optional[str] = None
    api_key: Optional[str] = None
    dimension: int = Field(default=1536, ge=1)
    collection_name: str = Field(default="ai_embeddings")
    timeout: int = Field(default=30, ge=1)


class CacheConfig(BaseModel):
    """Caching configuration."""
    enable_model_cache: bool = Field(default=True)
    model_cache_ttl: int = Field(default=3600, ge=60)  # 1 hour
    enable_response_cache: bool = Field(default=False)
    response_cache_ttl: int = Field(default=300, ge=60)  # 5 minutes
    cache_backend: str = Field(default="redis")  # "redis", "memory"


class Settings(BaseSettings):
    """Main application settings."""
    
    model_config = SettingsConfigDict(
        env_prefix="AI_PROVIDER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = Field(default="AI Provider Server")
    version: str = Field(default="1.0.0")
    debug: bool = Field(default=False)
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000, ge=1, le=65535)
    workers: int = Field(default=1, ge=1)

    # Sub-configurations
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    redis: RedisConfig = Field(default_factory=RedisConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    metrics: MetricsConfig = Field(default_factory=MetricsConfig)
    cache: CacheConfig = Field(default_factory=CacheConfig)
    
    # Provider configurations
    providers: List[ProviderConfig] = Field(default_factory=list)
    models: List[ModelConfig] = Field(default_factory=list)
    
    # Extension configurations
    mcp: MCPConfig = Field(default_factory=MCPConfig)
    vector_db: VectorDBConfig = Field(default_factory=VectorDBConfig)

    @validator('providers', pre=True)
    def parse_providers(cls, v):
        if isinstance(v, str):
            # Parse JSON string from environment
            import json
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                raise ValueError('Invalid JSON in providers configuration')
        return v

    @validator('models', pre=True)
    def parse_models(cls, v):
        if isinstance(v, str):
            # Parse JSON string from environment
            import json
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                raise ValueError('Invalid JSON in models configuration')
        return v

    def get_provider_by_name(self, name: str) -> Optional[ProviderConfig]:
        """Get provider configuration by name."""
        for provider in self.providers:
            if provider.name == name:
                return provider
        return None

    def get_enabled_providers(self) -> List[ProviderConfig]:
        """Get list of enabled providers sorted by priority."""
        enabled = [p for p in self.providers if p.enabled]
        return sorted(enabled, key=lambda p: p.priority)

    def get_active_models(self) -> List[ModelConfig]:
        """Get list of active (non-deprecated) models."""
        return [m for m in self.models if m.status == "active" and not m.deprecated]

    def get_models_by_provider(self, provider_name: str) -> List[ModelConfig]:
        """Get models for a specific provider."""
        return [m for m in self.models if m.provider == provider_name and m.status == "active"]


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Environment-specific configuration overrides
def get_environment() -> str:
    """Get current environment."""
    return os.getenv("ENVIRONMENT", "development").lower()


def is_development() -> bool:
    """Check if running in development mode."""
    return get_environment() == "development"


def is_production() -> bool:
    """Check if running in production mode."""
    return get_environment() == "production"


def is_testing() -> bool:
    """Check if running in test mode."""
    return get_environment() == "test"
