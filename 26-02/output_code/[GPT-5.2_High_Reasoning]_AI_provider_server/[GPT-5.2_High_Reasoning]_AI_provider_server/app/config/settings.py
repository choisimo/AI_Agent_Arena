from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AIPS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = "0.0.0.0"
    port: int = 8081
    debug: bool = False

    providers_config_path: str = "./config/providers.yaml"
    secrets_path: str = "./config/secrets.yaml"
    token_store_path: str = "./data/provider-tokens.json"

    models_dev_url: str = "https://models.dev/api.json"
    models_cache_ttl_seconds: int = 3600
    http_timeout_seconds: int = 120
    http_connect_timeout_seconds: int = 10

    auth_enabled: bool = False
    admin_master_key: str | None = None

    api_keys_storage_path: str = "./data/api-keys.json"

    rate_limit_enabled: bool = False
    rate_limit_requests_per_minute: int = 60


@lru_cache
def get_settings() -> Settings:
    return Settings()
