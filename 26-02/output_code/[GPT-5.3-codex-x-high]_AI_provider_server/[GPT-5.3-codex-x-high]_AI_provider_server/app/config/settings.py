from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="AI_PROVIDER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8088, ge=1, le=65535)
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")

    cors_origins: list[str] = Field(default_factory=lambda: ["*"])

    request_timeout_seconds: float = Field(default=120.0, gt=0)
    connect_timeout_seconds: float = Field(default=10.0, gt=0)

    startup_model_refresh: bool = Field(default=True)
    model_refresh_interval_seconds: int = Field(default=300, gt=5)
    model_cache_ttl_seconds: int = Field(default=120, gt=1)
    allow_deprecated_models: bool = Field(default=False)

    # Provider registry source (pick one)
    provider_registry_path: str | None = Field(default=None)
    provider_registry_json: str | None = Field(default=None)

    # Optional integration registry
    integration_targets_path: str | None = Field(default=None)
    integration_targets_json: str | None = Field(default=None)

    # MCP / skills / extensions
    mcp_enabled: bool = Field(default=True)
    agent_skills_enabled: bool = Field(default=True)

    # Vector backend configuration
    vector_backend: str = Field(default="memory")
    vector_collection_name: str = Field(default="ai_provider_documents")
    vector_dimension: int = Field(default=128, gt=4)
    qdrant_url: str | None = Field(default=None)
    qdrant_api_key_env: str | None = Field(default=None)

    # OpenAI compatibility defaults
    default_openai_model: str | None = Field(default=None)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> list[str]:
        if value is None:
            return ["*"]
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if isinstance(value, str):
            parsed = value.strip()
            if not parsed:
                return ["*"]
            if parsed.startswith("["):
                loaded = json.loads(parsed)
                if isinstance(loaded, list):
                    return [str(v).strip() for v in loaded if str(v).strip()]
            return [item.strip() for item in parsed.split(",") if item.strip()]
        raise ValueError("Invalid AI_PROVIDER_CORS_ORIGINS value")

    @field_validator("vector_backend")
    @classmethod
    def _normalize_vector_backend(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"memory", "qdrant"}:
            raise ValueError("AI_PROVIDER_VECTOR_BACKEND must be one of: memory, qdrant")
        return normalized

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        allowed = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        if normalized not in allowed:
            raise ValueError(f"AI_PROVIDER_LOG_LEVEL must be one of: {', '.join(sorted(allowed))}")
        return normalized

    def provider_registry_payload(self) -> dict[str, Any] | None:
        if not self.provider_registry_json:
            return None
        parsed = json.loads(self.provider_registry_json)
        if not isinstance(parsed, dict):
            raise ValueError("AI_PROVIDER_PROVIDER_REGISTRY_JSON must be a JSON object")
        return parsed

    def integration_targets_payload(self) -> dict[str, Any] | None:
        if not self.integration_targets_json:
            return None
        parsed = json.loads(self.integration_targets_json)
        if not isinstance(parsed, dict):
            raise ValueError("AI_PROVIDER_INTEGRATION_TARGETS_JSON must be a JSON object")
        return parsed


@lru_cache
def get_settings() -> Settings:
    return Settings()
