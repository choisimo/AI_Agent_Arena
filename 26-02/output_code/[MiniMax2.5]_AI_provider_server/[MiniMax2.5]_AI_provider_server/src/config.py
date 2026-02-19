from functools import lru_cache
from typing import Any

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Provider Server"
    app_version: str = "1.0.0"
    debug: bool = False

    host: str = "0.0.0.0"
    port: int = 8080

    cors_origins: list[str] = Field(default_factory=lambda: ["*"])
    cors_allow_credentials: bool = True
    cors_allow_methods: list[str] = Field(default_factory=lambda: ["*"])
    cors_allow_headers: list[str] = Field(default_factory=lambda: ["*"])

    models_cache_ttl: int = 3600

    providers: list[dict[str, Any]] = Field(default_factory=list)


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_config_from_file(config_path: str) -> dict[str, Any]:
    import json
    with open(config_path, "r") as f:
        return json.load(f)


def get_provider_configs() -> list[dict[str, Any]]:
    settings = get_settings()
    if settings.providers:
        return settings.providers
    
    configs = []
    
    configs.append({
        "provider_id": "opencode-zen",
        "name": "OpenCode Zen",
        "base_url": "https://opencode.ai/zen/v1",
        "auth_type": "api_key",
        "api_key": "public",
        "custom_endpoints": {
            "models_dev_url": "https://models.dev/api.json"
        }
    })
    
    return configs
