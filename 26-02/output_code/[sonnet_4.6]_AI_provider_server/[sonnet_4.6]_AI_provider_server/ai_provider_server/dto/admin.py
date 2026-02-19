"""Admin DTO schemas."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CreateApiKeyRequest(BaseModel):
    name: str = Field("Unnamed Key", min_length=1)
    owner_id: str = Field("default", alias="ownerId")
    owner_email: str | None = Field(None, alias="ownerEmail")
    requests_per_minute: int | None = Field(None, alias="requestsPerMinute")
    tokens_per_minute: int | None = Field(None, alias="tokensPerMinute")
    requests_per_day: int | None = Field(None, alias="requestsPerDay")
    permissions: dict[str, Any] | None = None

    model_config = {"populate_by_name": True}


class ApiKeyResponse(BaseModel):
    id: str
    prefix: str
    name: str
    owner_id: str = Field(..., alias="ownerId")
    status: str
    created_at: str = Field(..., alias="createdAt")
    last_used_at: str | None = Field(None, alias="lastUsedAt")
    total_requests: int = Field(0, alias="totalRequests")
    total_tokens: int = Field(0, alias="totalTokens")

    model_config = {"populate_by_name": True}


class ApiKeyListResponse(BaseModel):
    keys: list[ApiKeyResponse]
    total: int


class CreateApiKeyResponse(BaseModel):
    key: str
    id: str
    prefix: str
    name: str
    created_at: str = Field(..., alias="createdAt")

    model_config = {"populate_by_name": True}
