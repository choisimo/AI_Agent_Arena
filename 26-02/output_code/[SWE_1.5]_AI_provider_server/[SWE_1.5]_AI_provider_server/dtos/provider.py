"""
Provider Data Transfer Objects (DTOs)

Defines request/response schemas for provider operations.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Union
from enum import Enum

from pydantic import BaseModel, Field, validator


class ProviderType(str, Enum):
    """Provider types."""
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


# Request DTOs

class ProviderCreateRequest(BaseModel):
    """Request to create a new provider."""
    name: str = Field(..., min_length=1, max_length=100)
    type: ProviderType
    base_url: Optional[str] = Field(None, max_length=500)
    api_key: Optional[str] = Field(None, max_length=500)
    models_url: Optional[str] = Field(None, max_length=500)
    timeout: int = Field(default=120, ge=1, le=600)
    max_retries: int = Field(default=3, ge=0, le=10)
    auth_type: AuthType = Field(default=AuthType.API_KEY)
    enabled: bool = Field(default=True)
    priority: int = Field(default=100, ge=1, le=1000)
    rate_limit: Optional[Dict[str, Any]] = Field(default=None)
    capabilities: List[ModelCapability] = Field(default_factory=list)
    metadata: Optional[Dict[str, Any]] = Field(default=None)


class ProviderUpdateRequest(BaseModel):
    """Request to update a provider."""
    base_url: Optional[str] = Field(None, max_length=500)
    api_key: Optional[str] = Field(None, max_length=500)
    models_url: Optional[str] = Field(None, max_length=500)
    timeout: Optional[int] = Field(None, ge=1, le=600)
    max_retries: Optional[int] = Field(None, ge=0, le=10)
    auth_type: Optional[AuthType] = Field(None)
    enabled: Optional[bool] = Field(None)
    priority: Optional[int] = Field(None, ge=1, le=1000)
    rate_limit: Optional[Dict[str, Any]] = Field(None)
    capabilities: Optional[List[ModelCapability]] = Field(None)
    metadata: Optional[Dict[str, Any]] = Field(None)


class ModelCreateRequest(BaseModel):
    """Request to create a new model."""
    id: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=200)
    provider: str = Field(..., min_length=1, max_length=100)
    context_length: int = Field(..., ge=1)
    max_tokens: Optional[int] = Field(None, ge=1)
    input_cost: float = Field(default=0.0, ge=0)
    output_cost: float = Field(default=0.0, ge=0)
    capabilities: List[ModelCapability] = Field(default_factory=list)
    status: ModelStatus = Field(default=ModelStatus.ACTIVE)
    deprecated: bool = Field(default=False)
    deprecation_date: Optional[datetime] = Field(None)
    replacement_model: Optional[str] = Field(None, max_length=100)
    raw_data: Optional[Dict[str, Any]] = Field(default=None)


class ModelUpdateRequest(BaseModel):
    """Request to update a model."""
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    context_length: Optional[int] = Field(None, ge=1)
    max_tokens: Optional[int] = Field(None, ge=1)
    input_cost: Optional[float] = Field(None, ge=0)
    output_cost: Optional[float] = Field(None, ge=0)
    capabilities: Optional[List[ModelCapability]] = Field(None)
    status: Optional[ModelStatus] = Field(None)
    deprecated: Optional[bool] = Field(None)
    deprecation_date: Optional[datetime] = Field(None)
    replacement_model: Optional[str] = Field(None, max_length=100)
    raw_data: Optional[Dict[str, Any]] = Field(None)


class ProviderSyncRequest(BaseModel):
    """Request to sync provider models."""
    provider_name: str = Field(..., min_length=1, max_length=100)
    force_refresh: bool = Field(default=False)


class ModelListRequest(BaseModel):
    """Request to list models with filters."""
    provider: Optional[str] = Field(None, max_length=100)
    capability: Optional[ModelCapability] = Field(None)
    status: Optional[ModelStatus] = Field(None)
    include_deprecated: bool = Field(default=False)
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


# Response DTOs

class ProviderResponse(BaseModel):
    """Provider response."""
    name: str
    type: ProviderType
    base_url: Optional[str]
    models_url: Optional[str]
    timeout: int
    max_retries: int
    auth_type: AuthType
    enabled: bool
    priority: int
    rate_limit: Optional[Dict[str, Any]]
    capabilities: List[ModelCapability]
    metadata: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    last_sync: Optional[datetime] = None
    status: str = "healthy"

    class Config:
        from_attributes = True


class ModelResponse(BaseModel):
    """Model response."""
    id: str
    name: str
    provider: str
    context_length: int
    max_tokens: Optional[int]
    input_cost: float
    output_cost: float
    capabilities: List[ModelCapability]
    status: ModelStatus
    deprecated: bool
    deprecation_date: Optional[datetime]
    replacement_model: Optional[str]
    created_at: datetime
    updated_at: datetime
    last_updated: datetime

    class Config:
        from_attributes = True


class ModelListResponse(BaseModel):
    """Model list response."""
    models: List[ModelResponse]
    total: int
    limit: int
    offset: int
    has_more: bool


class ProviderListResponse(BaseModel):
    """Provider list response."""
    providers: List[ProviderResponse]
    total: int
    enabled: int
    disabled: int


class ProviderSyncResponse(BaseModel):
    """Provider sync response."""
    provider_name: str
    sync_status: str
    models_found: int
    models_added: int
    models_updated: int
    models_removed: int
    errors: List[str] = Field(default_factory=list)
    sync_time: datetime


class ProviderHealthResponse(BaseModel):
    """Provider health check response."""
    provider_name: str
    status: str
    latency_ms: Optional[int] = None
    error_message: Optional[str] = None
    last_check: datetime


class TopologyAnalysisResponse(BaseModel):
    """Topology analysis response."""
    has_conflicts: bool
    conflicts: Dict[str, List[str]]
    recommendations: List[str]
    fallback_chain: List[str]


class ModelMetricsResponse(BaseModel):
    """Model metrics response."""
    model_id: str
    request_count: int
    success_rate: float
    average_latency_ms: float
    error_rate: float
    last_used: Optional[datetime] = None


class ProviderMetricsResponse(BaseModel):
    """Provider metrics response."""
    provider_name: str
    total_requests: int
    success_rate: float
    average_latency_ms: float
    error_rate: float
    models_count: int
    active_models: int
    last_sync: Optional[datetime] = None


# OpenAI Compatible DTOs

class OpenAIModel(BaseModel):
    """OpenAI model format."""
    id: str
    object: str = "model"
    created: int
    owned_by: str
    permission: List[Any] = Field(default_factory=list)
    root: str
    parent: Optional[str] = None


class OpenAIModelsResponse(BaseModel):
    """OpenAI models list response."""
    object: str = "list"
    data: List[OpenAIModel]


class OpenAIError(BaseModel):
    """OpenAI error format."""
    message: str
    type: str
    param: Optional[str] = None
    code: Optional[str] = None


class OpenAIErrorResponse(BaseModel):
    """OpenAI error response."""
    error: OpenAIError


# Validation

class ValidationError(BaseModel):
    """Validation error details."""
    field: str
    message: str
    value: Any


class ValidationErrorResponse(BaseModel):
    """Validation error response."""
    detail: List[ValidationError]


# Utility DTOs

class SuccessResponse(BaseModel):
    """Generic success response."""
    success: bool = True
    message: str
    data: Optional[Dict[str, Any]] = Field(default=None)


class ErrorResponse(BaseModel):
    """Generic error response."""
    success: bool = False
    error: str
    code: str
    details: Optional[Dict[str, Any]] = Field(default=None)


class BatchOperationResponse(BaseModel):
    """Batch operation response."""
    total: int
    successful: int
    failed: int
    errors: List[str] = Field(default_factory=list)
