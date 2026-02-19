"""
Provider Domain Models

Defines core domain entities for AI providers and models.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Set
from dataclasses import dataclass, field


class ProviderType(str, Enum):
    """Supported provider types."""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    AZURE = "azure"
    CUSTOM = "custom"
    OPENCODE_ZEN = "opencode_zen"
    GITHUB_COPILOT = "github_copilot"


class AuthType(str, Enum):
    """Authentication types."""
    API_KEY = "api_key"
    OAUTH = "oauth"
    DEVICE_CODE = "device_code"
    BEARER_TOKEN = "bearer_token"
    BASIC_AUTH = "basic_auth"


class ModelStatus(str, Enum):
    """Model status values."""
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    BETA = "beta"
    DISABLED = "disabled"


class ModelCapability(str, Enum):
    """Model capabilities."""
    CHAT = "chat"
    COMPLETIONS = "completions"
    EMBEDDINGS = "embeddings"
    VISION = "vision"
    FUNCTION_CALLING = "function_calling"
    STREAMING = "streaming"
    JSON_MODE = "json_mode"
    MULTIMODAL = "multimodal"


@dataclass
class ModelInfo:
    """Model information and metadata."""
    id: str
    name: str
    provider_name: str
    context_length: int
    max_tokens: Optional[int] = None
    input_cost: float = 0.0
    output_cost: float = 0.0
    capabilities: Set[ModelCapability] = field(default_factory=set)
    status: ModelStatus = ModelStatus.ACTIVE
    deprecated: bool = False
    deprecation_date: Optional[datetime] = None
    replacement_model: Optional[str] = None
    raw_data: Dict[str, Any] = field(default_factory=dict)
    last_updated: datetime = field(default_factory=datetime.utcnow)

    def is_active(self) -> bool:
        """Check if model is active and usable."""
        return self.status == ModelStatus.ACTIVE and not self.deprecated

    def has_capability(self, capability: ModelCapability) -> bool:
        """Check if model has specific capability."""
        return capability in self.capabilities

    def get_openai_format(self) -> Dict[str, Any]:
        """Convert to OpenAI model format."""
        return {
            "id": f"{self.provider_name}/{self.id}",
            "object": "model",
            "created": int(self.last_updated.timestamp()),
            "owned_by": self.provider_name,
            "permission": [],
            "root": self.id,
            "parent": None,
        }

    def get_provider_model_id(self) -> str:
        """Get the model ID as used by the provider."""
        return self.raw_data.get("provider_model_id", self.id)


@dataclass
class ProviderConfig:
    """Provider configuration."""
    name: str
    type: ProviderType
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    models_url: Optional[str] = None
    timeout: int = 120
    max_retries: int = 3
    auth_type: AuthType = AuthType.API_KEY
    enabled: bool = True
    priority: int = 100
    rate_limit: Optional[Dict[str, Any]] = None
    capabilities: Set[ModelCapability] = field(default_factory=set)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def is_enabled(self) -> bool:
        """Check if provider is enabled."""
        return self.enabled

    def has_capability(self, capability: ModelCapability) -> bool:
        """Check if provider supports specific capability."""
        return capability in self.capabilities


@dataclass
class ProviderTopology:
    """Provider topology and conflict resolution."""
    providers: Dict[str, ProviderConfig] = field(default_factory=dict)
    conflicts: Dict[str, List[str]] = field(default_factory=dict)
    fallback_chain: List[str] = field(default_factory=list)

    def add_provider(self, provider: ProviderConfig) -> None:
        """Add provider to topology."""
        self.providers[provider.name] = provider
        self._detect_conflicts()

    def remove_provider(self, provider_name: str) -> None:
        """Remove provider from topology."""
        if provider_name in self.providers:
            del self.providers[provider_name]
            self._detect_conflicts()

    def get_provider(self, name: str) -> Optional[ProviderConfig]:
        """Get provider by name."""
        return self.providers.get(name)

    def get_enabled_providers(self) -> List[ProviderConfig]:
        """Get enabled providers sorted by priority."""
        enabled = [p for p in self.providers.values() if p.enabled]
        return sorted(enabled, key=lambda p: p.priority)

    def has_conflicts(self) -> bool:
        """Check if there are any conflicts."""
        return len(self.conflicts) > 0

    def get_conflicts_for_provider(self, provider_name: str) -> List[str]:
        """Get conflicts for specific provider."""
        return self.conflicts.get(provider_name, [])

    def _detect_conflicts(self) -> None:
        """Detect potential conflicts between providers."""
        self.conflicts.clear()
        
        # Check for duplicate model IDs across providers
        model_ids = {}
        for provider_name, provider in self.providers.items():
            # This would be populated from actual model data
            # For now, just check for duplicate provider names
            pass

    def resolve_conflicts(self, resolution_strategy: str = "priority") -> None:
        """Resolve conflicts using specified strategy."""
        if resolution_strategy == "priority":
            # Keep highest priority provider in conflicts
            for conflicting_providers in self.conflicts.values():
                if len(conflicting_providers) > 1:
                    # Sort by priority and disable lower priority ones
                    sorted_providers = sorted(
                        conflicting_providers,
                        key=lambda p: self.providers[p].priority,
                        reverse=True
                    )
                    for provider_name in sorted_providers[1:]:
                        self.providers[provider_name].enabled = False


@dataclass
class ModelRegistry:
    """Registry of all available models."""
    models: Dict[str, ModelInfo] = field(default_factory=dict)
    provider_models: Dict[str, List[str]] = field(default_factory=dict)
    capability_models: Dict[ModelCapability, List[str]] = field(default_factory=dict)

    def add_model(self, model: ModelInfo) -> None:
        """Add model to registry."""
        self.models[model.id] = model
        
        # Update provider index
        if model.provider_name not in self.provider_models:
            self.provider_models[model.provider_name] = []
        if model.id not in self.provider_models[model.provider_name]:
            self.provider_models[model.provider_name].append(model.id)
        
        # Update capability index
        for capability in model.capabilities:
            if capability not in self.capability_models:
                self.capability_models[capability] = []
            if model.id not in self.capability_models[capability]:
                self.capability_models[capability].append(model.id)

    def remove_model(self, model_id: str) -> None:
        """Remove model from registry."""
        if model_id not in self.models:
            return
        
        model = self.models[model_id]
        
        # Remove from provider index
        if model.provider_name in self.provider_models:
            if model_id in self.provider_models[model.provider_name]:
                self.provider_models[model.provider_name].remove(model_id)
        
        # Remove from capability index
        for capability in model.capabilities:
            if capability in self.capability_models:
                if model_id in self.capability_models[capability]:
                    self.capability_models[capability].remove(model_id)
        
        # Remove from main registry
        del self.models[model_id]

    def get_model(self, model_id: str) -> Optional[ModelInfo]:
        """Get model by ID."""
        return self.models.get(model_id)

    def get_models_by_provider(self, provider_name: str) -> List[ModelInfo]:
        """Get all models for a provider."""
        model_ids = self.provider_models.get(provider_name, [])
        return [self.models[mid] for mid in model_ids if mid in self.models]

    def get_models_by_capability(self, capability: ModelCapability) -> List[ModelInfo]:
        """Get all models with specific capability."""
        model_ids = self.capability_models.get(capability, [])
        return [self.models[mid] for mid in model_ids if mid in self.models]

    def get_active_models(self) -> List[ModelInfo]:
        """Get all active models."""
        return [m for m in self.models.values() if m.is_active()]

    def get_deprecated_models(self) -> List[ModelInfo]:
        """Get all deprecated models."""
        return [m for m in self.models.values() if m.deprecated]

    def find_replacements(self, deprecated_model_id: str) -> List[ModelInfo]:
        """Find replacement models for deprecated model."""
        if deprecated_model_id not in self.models:
            return []
        
        model = self.models[deprecated_model_id]
        if not model.replacement_model:
            return []
        
        replacements = []
        for replacement_id in model.replacement_model.split(","):
            replacement_id = replacement_id.strip()
            if replacement_id in self.models:
                replacements.append(self.models[replacement_id])
        
        return replacements
