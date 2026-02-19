from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SkillInfo(BaseModel):
    name: str
    description: str


class SkillInvokeRequest(BaseModel):
    name: str
    payload: dict[str, Any] = Field(default_factory=dict)
