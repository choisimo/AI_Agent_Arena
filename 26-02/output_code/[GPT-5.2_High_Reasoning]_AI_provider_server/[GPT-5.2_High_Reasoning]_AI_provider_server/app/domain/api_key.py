from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ApiKeyOwner(BaseModel):
    type: str = "user"
    id: str
    email: str | None = None


class ApiKeyPermissions(BaseModel):
    models: list[str] = Field(default_factory=lambda: ["*"])
    endpoints: list[str] = Field(default_factory=lambda: ["*"])
    actions: list[str] = Field(default_factory=lambda: ["read", "write"])


class ApiKeyUsage(BaseModel):
    total_requests: int = 0
    total_tokens: int = 0
    last_reset_at: datetime = Field(default_factory=datetime.utcnow)


class ApiKeyRecord(BaseModel):
    id: str
    prefix: str
    hashed_key: str
    name: str
    owner: ApiKeyOwner
    permissions: ApiKeyPermissions = Field(default_factory=ApiKeyPermissions)
    status: str = "active"

    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_used_at: datetime | None = None
    expires_at: datetime | None = None

    usage: ApiKeyUsage = Field(default_factory=ApiKeyUsage)

    meta: dict[str, Any] = Field(default_factory=dict)
