from __future__ import annotations

from dataclasses import dataclass

from app.domain.provider_config import ProviderConfig
from app.providers.auth_strategies import ApiKeyAuthStrategy, AuthStrategy, BearerTokenAuthStrategy
from app.providers.openai_compatible_provider import OpenAICompatibleProvider
from app.providers.token_store_auth import TokenStoreBearerAuthStrategy
from app.repositories.token_repository import TokenRepository
from app.repositories.provider_config_repository import ProviderConfigRepository
from app.repositories.secrets_repository import SecretsRepository
from app.services.http_client_service import HttpClientService
from app.utils.errors import ConfigError


@dataclass(frozen=True)
class ProviderBundle:
    config: ProviderConfig
    provider: OpenAICompatibleProvider


class ProviderManagerService:
    def __init__(
        self,
        config_repo: ProviderConfigRepository,
        secrets_repo: SecretsRepository,
        http_client: HttpClientService,
        token_repo: TokenRepository,
    ):
        self._config_repo = config_repo
        self._secrets_repo = secrets_repo
        self._http_client = http_client
        self._token_repo = token_repo

    def load_configs(self) -> list[ProviderConfig]:
        cfg = self._config_repo.load()
        provider_ids = [p.id for p in cfg.providers]
        if len(provider_ids) != len(set(provider_ids)):
            raise ConfigError("Duplicate provider ids in providers.yaml")
        return [p for p in cfg.providers if p.enabled]

    def get_default_provider_order(self) -> list[str]:
        cfg = self._config_repo.load()
        return cfg.default_provider_order

    def build_provider(self, provider_id: str) -> ProviderBundle:
        cfg = self._config_repo.load()
        p = next((x for x in cfg.providers if x.id == provider_id and x.enabled), None)
        if p is None:
            raise ConfigError(f"Provider not found or disabled: {provider_id}")

        if p.type != "openai_compatible":
            raise ConfigError(f"Unsupported provider type: {p.type}")

        auth = self._build_auth_strategy(p)
        provider = OpenAICompatibleProvider(provider_id=p.id, base_url=p.base_url, auth=auth, http_client=self._http_client)
        return ProviderBundle(config=p, provider=provider)

    def _build_auth_strategy(self, p: ProviderConfig) -> AuthStrategy:
        if p.auth.type in ("api_key", "bearer_token"):
            if not p.auth.secret_key_ref:
                raise ConfigError(f"Provider '{p.id}' auth.secret_key_ref is required")
            secret = self._secrets_repo.get_secret(p.auth.secret_key_ref)
            if not secret:
                raise ConfigError(f"Secret not found for provider '{p.id}': {p.auth.secret_key_ref}")
            if p.auth.type == "api_key":
                return ApiKeyAuthStrategy(api_key=secret)
            return BearerTokenAuthStrategy(token=secret)

        if p.auth.type == "device_code":
            return TokenStoreBearerAuthStrategy(provider_id=p.id, token_repo=self._token_repo)

        raise ConfigError(f"Unknown auth strategy: {p.auth.type}")
