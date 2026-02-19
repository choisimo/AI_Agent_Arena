import httpx
import logging
from typing import Dict, List, Optional
from app.models.domain import ProviderConfig, ModelInfo
from app.providers.base import BaseProvider
from app.providers.impl.openai import OpenAIProvider
# Import other providers here

logger = logging.getLogger(__name__)

class ProviderRegistry:
    def __init__(self):
        self._providers: Dict[str, BaseProvider] = {}
        self._model_map: Dict[str, str] = {} # global_model_id -> provider_id

    def register_provider(self, config: ProviderConfig):
        # Factory logic could be more sophisticated
        if "openai" in config.provider_id.lower() or config.extra_config.get("type") == "openai":
            provider = OpenAIProvider(config)
        else:
            # Default to OpenAI compatible for now
            provider = OpenAIProvider(config)
            
        self._providers[config.provider_id] = provider
        logger.info(f"Registered provider: {config.provider_id}")

    def get_provider(self, provider_id: str) -> Optional[BaseProvider]:
        return self._providers.get(provider_id)

    def list_providers(self) -> List[BaseProvider]:
        return list(self._providers.values())
        
    async def initialize_providers_from_env(self):
        # Logic to read env vars and register providers
        # This is a placeholder for dynamic discovery
        pass

# Global registry instance
registry = ProviderRegistry()
