"""
Provider factory: builds the provider chain and model registry from settings.
"""
from __future__ import annotations

from functools import lru_cache

from ..config import get_settings
from ..domain.enums import AuthMethod, ProviderType
from ..domain.value_objects import ProviderCredential
from .anthropic_provider import AnthropicProvider
from .chain import ProviderChain
from .copilot import CopilotProvider
from .custom_provider import CustomProvider
from .google_provider import GoogleProvider
from .mistral_provider import MistralProvider
from .openai_provider import OpenAIProvider
from .opencode import OpenCodeProvider
from .registry import ModelRegistry
from .topology import ProviderTopology
from .zen import ZenProvider


def _build_opencode(settings) -> OpenCodeProvider:
    cred = ProviderCredential(
        provider_type=ProviderType.OPENCODE,
        auth_method=AuthMethod.NO_AUTH,
        base_url=settings.opencode.base_url,
    )
    return OpenCodeProvider(cred)


def _build_zen(settings) -> ZenProvider:
    cred = ProviderCredential(
        provider_type=ProviderType.ZEN,
        auth_method=AuthMethod.API_KEY,
        api_key=settings.zen.api_key,
        base_url=settings.zen.api_base,
    )
    return ZenProvider(cred)


def _build_copilot(settings) -> CopilotProvider:
    cred = ProviderCredential(
        provider_type=ProviderType.COPILOT,
        auth_method=AuthMethod.BEARER_TOKEN,
        bearer_token=settings.copilot.token,
        base_url=settings.copilot.api_base,
    )
    return CopilotProvider(cred)


def _build_openai(settings) -> OpenAIProvider:
    cred = ProviderCredential(
        provider_type=ProviderType.OPENAI,
        auth_method=AuthMethod.API_KEY,
        api_key=settings.openai.api_key,
        base_url=settings.openai.api_base,
        extra={"org_id": settings.openai.org_id} if settings.openai.org_id else {},
    )
    return OpenAIProvider(cred)


def _build_anthropic(settings) -> AnthropicProvider:
    cred = ProviderCredential(
        provider_type=ProviderType.ANTHROPIC,
        auth_method=AuthMethod.API_KEY,
        api_key=settings.anthropic.api_key,
        base_url=settings.anthropic.api_base,
    )
    return AnthropicProvider(cred)


def _build_google(settings) -> GoogleProvider:
    cred = ProviderCredential(
        provider_type=ProviderType.GOOGLE,
        auth_method=AuthMethod.API_KEY,
        api_key=settings.google.api_key,
        base_url=settings.google.api_base,
    )
    return GoogleProvider(cred)


def _build_mistral(settings) -> MistralProvider:
    cred = ProviderCredential(
        provider_type=ProviderType.MISTRAL,
        auth_method=AuthMethod.API_KEY,
        api_key=settings.mistral.api_key,
        base_url=settings.mistral.api_base,
    )
    return MistralProvider(cred)


def _build_custom(settings) -> CustomProvider | None:
    if not settings.custom_provider.api_base:
        return None
    cred = ProviderCredential(
        provider_type=ProviderType.CUSTOM,
        auth_method=AuthMethod.API_KEY,
        api_key=settings.custom_provider.api_key,
        base_url=settings.custom_provider.api_base,
        extra={"provider_name": settings.custom_provider.provider_name or "custom"},
    )
    return CustomProvider(cred)


_BUILDER_MAP = {
    "opencode": _build_opencode,
    "zen": _build_zen,
    "copilot": _build_copilot,
    "openai": _build_openai,
    "anthropic": _build_anthropic,
    "google": _build_google,
    "mistral": _build_mistral,
    "custom": _build_custom,
}


@lru_cache(maxsize=1)
def create_provider_chain() -> ProviderChain:
    settings = get_settings()
    chain_list = settings.provider_topology.chain_list

    providers = []
    for name in chain_list:
        builder = _BUILDER_MAP.get(name)
        if builder is None:
            continue
        provider = builder(settings)
        if provider is not None:
            providers.append(provider)

    topology = ProviderTopology(providers)
    return ProviderChain(topology)


@lru_cache(maxsize=1)
def create_model_registry() -> ModelRegistry:
    return ModelRegistry()
