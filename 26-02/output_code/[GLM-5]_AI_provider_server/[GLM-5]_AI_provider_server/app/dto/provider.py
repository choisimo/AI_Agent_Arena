"""Provider and model DTOs."""

from datetime import datetime
from typing import Any

from pydantic import Field

from app.dto.base import BaseDTO, IdMixin, PaginatedResponse, PaginationParams


class ModelCostDTO(BaseDTO):
    """Model cost information."""

    input_per_token: float = 0.0
    output_per_token: float = 0.0
    currency: str = "USD"
    is_free: bool = True


class ModelCapabilitiesDTO(BaseDTO):
    """Model capabilities."""

    text: bool = True
    vision: bool = False
    audio: bool = False
    video: bool = False
    tool_call: bool = False
    streaming: bool = True
    reasoning: bool = False
    function_calling: bool = False


class ModelDTO(BaseDTO):
    """Model information."""

    id: str
    name: str
    provider_id: str
    status: str = "active"
    cost: ModelCostDTO = Field(default_factory=ModelCostDTO)
    context_length: int = 8192
    max_output_tokens: int = 4096
    capabilities: ModelCapabilitiesDTO = Field(default_factory=ModelCapabilitiesDTO)
    created_at: datetime | None = None
    updated_at: datetime | None = None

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


class ProviderDTO(BaseDTO):
    """Provider information."""

    id: str
    name: str
    display_name: str
    description: str = ""
    status: str = "active"
    priority: int = 100
    models_count: int = 0
    free_models_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ProviderDetailDTO(ProviderDTO):
    """Detailed provider information with models."""

    models: list[ModelDTO] = Field(default_factory=list)


class ModelListResponse(BaseDTO):
    """OpenAI-compatible model list response."""

    object: str = "list"
    data: list[dict[str, Any]]


class ProviderListParams(PaginationParams):
    """Provider list query parameters."""

    status: str | None = None
    has_free_models: bool | None = None


class ProviderListResponse(PaginatedResponse[ProviderDTO]):
    """Paginated provider list response."""

    pass


class ModelListParams(PaginationParams):
    """Model list query parameters."""

    provider_id: str | None = None
    status: str | None = None
    is_free: bool | None = None
    capability: str | None = None


class ModelListResponse(PaginatedResponse[ModelDTO]):
    """Paginated model list response."""

    pass


class ProviderConfigDTO(BaseDTO):
    """Provider configuration for creation/update."""

    name: str
    display_name: str
    description: str = ""
    base_url: str
    auth_type: str = "none"
    api_key: str | None = None
    priority: int = 100
    headers: dict[str, str] = Field(default_factory=dict)
    timeout: int = 120


class ProviderStatusUpdate(BaseDTO):
    """Provider status update request."""

    status: str
    reason: str | None = None


class ModelStatusUpdate(BaseDTO):
    """Model status update request."""

    model_id: str
    status: str
    reason: str | None = None
