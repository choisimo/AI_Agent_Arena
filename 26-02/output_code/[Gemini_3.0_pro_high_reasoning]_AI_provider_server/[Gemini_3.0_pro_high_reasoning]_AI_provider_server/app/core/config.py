import logging
from functools import lru_cache
from typing import List, Optional, Dict, Any
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )

    # Server Configuration
    PROJECT_NAME: str = "AI Provider Server"
    VERSION: str = "0.1.0"
    API_V1_STR: str = "/api/v1"
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DEBUG: bool = False
    
    # CORS
    BACKEND_CORS_ORIGINS: List[str] = ["*"]

    # External Provider Configuration (can be overridden by env vars)
    # Example: PROVIDER_OPENAI_API_KEY=sk-...
    # These will be loaded dynamically, but we can define common ones here
    
    # Model Fetching
    MODELS_DEV_URL: str = "https://models.dev/api.json" # Fallback or example
    MODELS_CACHE_TTL: int = 3600
    
    # Logging
    LOG_LEVEL: str = "INFO"

@lru_cache
def get_settings() -> Settings:
    return Settings()

def setup_logging():
    settings = get_settings()
    logging.basicConfig(
        level=settings.LOG_LEVEL,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
