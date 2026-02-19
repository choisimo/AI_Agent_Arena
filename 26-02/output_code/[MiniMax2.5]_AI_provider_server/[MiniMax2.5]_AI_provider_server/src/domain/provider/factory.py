import logging
from typing import Type

from .base import AuthType, ProviderConfig
from .implementations import (
    AnthropicProvider,
    AzureOpenAIProvider,
    GitHubCopilotProvider,
    OpenAIProvider,
    OpenCodeZenProvider,
)

logger = logging.getLogger(__name__)

PROVIDER_CLASSES: dict[str, Type[OpenAIProvider]] = {
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "azure": AzureOpenAIProvider,
    "opencode-zen": OpenCodeZenProvider,
    "github-copilot": GitHubCopilotProvider,
}


class ProviderFactory:
    @staticmethod
    def create(provider_id: str, config: ProviderConfig) -> OpenAIProvider:
        provider_class = PROVIDER_CLASSES.get(provider_id.lower())
        if not provider_class:
            raise ValueError(f"Unknown provider: {provider_id}. Available: {list(PROVIDER_CLASSES.keys())}")
        return provider_class(config)

    @staticmethod
    def register_provider(provider_id: str, provider_class: Type[OpenAIProvider]) -> None:
        PROVIDER_CLASSES[provider_id.lower()] = provider_class
        logger.info(f"Registered custom provider: {provider_id}")

    @staticmethod
    def get_available_providers() -> list[str]:
        return list(PROVIDER_CLASSES.keys())
