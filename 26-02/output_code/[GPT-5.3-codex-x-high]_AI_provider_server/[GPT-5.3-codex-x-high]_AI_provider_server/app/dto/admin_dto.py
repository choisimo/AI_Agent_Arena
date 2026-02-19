from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    timestamp: datetime
    providers: int
    active_models: int
    source_errors: dict[str, str] = Field(default_factory=dict)


class ReadyResponse(BaseModel):
    status: str
    details: dict[str, Any] = Field(default_factory=dict)


class RefreshResponse(BaseModel):
    refreshed_at: datetime
    total_models: int
    active_models: int
    deprecated_models: int
    source_errors: dict[str, str] = Field(default_factory=dict)
