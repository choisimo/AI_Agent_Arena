import logging
from typing import Any

from src.domain.provider import AuthType, BaseProvider, ProviderConfig, ProviderFactory, ProviderRegistry

logger = logging.getLogger(__name__)


class ProviderService:
    def __init__(self, registry: ProviderRegistry):
        self._registry = registry

    async def initialize_providers(self, configs: list[dict[str, Any]]) -> None:
        for config_dict in configs:
            try:
                config = self._parse_config(config_dict)
                provider = ProviderFactory.create(config_dict["provider_id"], config)
                await provider.initialize()
                self._registry.register(provider)
                logger.info(f"Initialized provider: {config_dict['provider_id']}")
            except Exception as e:
                logger.error(f"Failed to initialize provider {config_dict.get('provider_id')}: {e}")
                raise

    def _parse_config(self, config_dict: dict[str, Any]) -> ProviderConfig:
        auth_type = AuthType(config_dict.get("auth_type", "api_key"))
        
        return ProviderConfig(
            name=config_dict.get("name", config_dict["provider_id"]),
            base_url=config_dict["base_url"],
            auth_type=auth_type,
            api_key=config_dict.get("api_key"),
            organization=config_dict.get("organization"),
            project=config_dict.get("project"),
            timeout=config_dict.get("timeout", 120.0),
            max_retries=config_dict.get("max_retries", 3),
            headers=config_dict.get("headers", {}),
            custom_endpoints=config_dict.get("custom_endpoints", {}),
        )

    async def get_chat_completion(
        self,
        model: str,
        messages: list[dict[str, Any]],
        **kwargs: Any
    ) -> dict[str, Any]:
        if "/" not in model:
            raise ValueError(f"Invalid model format: {model}. Use format: provider_id/model_id")

        provider_id, model_id = model.split("/", 1)
        provider = self._registry.get(provider_id)
        
        if not provider:
            raise ValueError(f"Provider not found: {provider_id}")

        return await provider.chat_completions(model_id, messages, **kwargs)

    async def stream_chat_completion(
        self,
        model: str,
        messages: list[dict[str, Any]],
        **kwargs: Any
    ):
        if "/" not in model:
            raise ValueError(f"Invalid model format: {model}. Use format: provider_id/model_id")

        provider_id, model_id = model.split("/", 1)
        provider = self._registry.get(provider_id)
        
        if not provider:
            raise ValueError(f"Provider not found: {provider_id}")

        kwargs["stream"] = True
        return await provider.chat_completions(model_id, messages, **kwargs)

    def list_providers(self) -> list[str]:
        return self._registry.list_providers()

    def get_provider_info(self, provider_id: str) -> dict[str, Any] | None:
        provider = self._registry.get(provider_id)
        if not provider:
            return None

        return {
            "provider_id": provider.provider_id,
            "provider_name": provider.provider_name,
            "base_url": provider.config.base_url,
            "auth_type": provider.config.auth_type.value,
            "capabilities": [c.value for c in provider.get_capabilities()],
        }

    async def close_providers(self) -> None:
        await self._registry.close_all()
