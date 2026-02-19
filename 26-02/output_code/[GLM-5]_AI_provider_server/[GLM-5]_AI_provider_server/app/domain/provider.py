"""Provider domain entity."""

from dataclasses import dataclass, field
from typing import Any

from app.domain.base import (
    AuthType,
    Capabilities,
    ContextWindow,
    Cost,
    EntityId,
    Metadata,
    ProviderStatus,
    RateLimit,
    TimestampMixin,
)


@dataclass
class ProviderModel:
    """Model offered by a provider."""

    id: str
    name: str
    provider_id: str
    cost: Cost = field(default_factory=Cost)
    context_window: ContextWindow = field(default_factory=ContextWindow)
    capabilities: Capabilities = field(default_factory=Capabilities)
    status: str = "active"
    metadata: Metadata = field(default_factory=Metadata)

    @property
    def is_free(self) -> bool:
        """Check if this model is free to use."""
        return self.cost.is_free

    @property
    def is_available(self) -> bool:
        """Check if this model is available for use."""
        return self.status not in ("deprecated", "sunset")

    def to_openai_format(self) -> dict[str, Any]:
        """Convert to OpenAI model format."""
        import time

        return {
            "id": f"{self.provider_id}/{self.id}",
            "object": "model",
            "created": int(time.time()),
            "owned_by": self.provider_id,
            "permission": [],
            "root": self.id,
            "parent": None,
        }


@dataclass
class ProviderConfig:
    """Configuration for connecting to a provider."""

    base_url: str
    auth_type: AuthType = AuthType.NONE
    api_key: str | None = None
    token: str | None = None
    headers: dict[str, str] = field(default_factory=dict)
    timeout: int = 120
    connect_timeout: int = 10
    max_retries: int = 3

    def get_auth_headers(self) -> dict[str, str]:
        """Get authentication headers for requests."""
        headers = self.headers.copy()

        if self.auth_type == AuthType.API_KEY and self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        elif self.auth_type == AuthType.OAUTH2 and self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        return headers


@dataclass
class Provider(EntityId, TimestampMixin):
    """AI Provider entity."""

    id: str
    name: str
    display_name: str
    description: str = ""
    config: ProviderConfig = field(default_factory=lambda: ProviderConfig(base_url=""))
    models: dict[str, ProviderModel] = field(default_factory=dict)
    status: ProviderStatus = ProviderStatus.ACTIVE
    priority: int = 100
    rate_limit: RateLimit = field(default_factory=RateLimit)
    metadata: Metadata = field(default_factory=Metadata)

    @property
    def is_available(self) -> bool:
        """Check if provider is available for use."""
        return self.status == ProviderStatus.ACTIVE

    @property
    def free_models(self) -> list[ProviderModel]:
        """Get list of free models."""
        return [m for m in self.models.values() if m.is_free and m.is_available]

    @property
    def available_models(self) -> list[ProviderModel]:
        """Get list of available models."""
        return [m for m in self.models.values() if m.is_available]

    def get_model(self, model_id: str) -> ProviderModel | None:
        """Get a specific model by ID."""
        # Handle provider/model format
        if "/" in model_id:
            _, model_id = model_id.split("/", 1)
        return self.models.get(model_id)

    def add_model(self, model: ProviderModel) -> None:
        """Add a model to this provider."""
        self.models[model.id] = model
        self.touch()

    def remove_model(self, model_id: str) -> bool:
        """Remove a model from this provider."""
        if model_id in self.models:
            del self.models[model_id]
            self.touch()
            return True
        return False

    def update_model_status(self, model_id: str, status: str) -> bool:
        """Update the status of a model."""
        model = self.models.get(model_id)
        if model:
            model.status = status
            self.touch()
            return True
        return False

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "id": self.id,
            "name": self.name,
            "display_name": self.display_name,
            "description": self.description,
            "status": self.status.value,
            "priority": self.priority,
            "models_count": len(self.models),
            "free_models_count": len(self.free_models),
        }


@dataclass
class ProviderTopology:
    """Topology of providers for conflict prevention and load balancing."""

    providers: dict[str, Provider] = field(default_factory=dict)
    priority_order: list[str] = field(default_factory=list)

    def add_provider(self, provider: Provider) -> None:
        """Add a provider to the topology."""
        self.providers[provider.id] = provider
        self._rebuild_priority_order()

    def remove_provider(self, provider_id: str) -> None:
        """Remove a provider from the topology."""
        self.providers.pop(provider_id, None)
        self._rebuild_priority_order()

    def get_provider(self, provider_id: str) -> Provider | None:
        """Get a provider by ID."""
        return self.providers.get(provider_id)

    def get_ordered_providers(self) -> list[Provider]:
        """Get providers ordered by priority."""
        return [self.providers[pid] for pid in self.priority_order if pid in self.providers]

    def find_model(self, model_id: str) -> tuple[Provider, ProviderModel] | None:
        """Find a model across all providers."""
        for provider in self.get_ordered_providers():
            model = provider.get_model(model_id)
            if model:
                return provider, model
        return None

    def _rebuild_priority_order(self) -> None:
        """Rebuild the priority order list."""
        sorted_providers = sorted(
            self.providers.values(),
            key=lambda p: (p.priority, p.name),
        )
        self.priority_order = [p.id for p in sorted_providers]
