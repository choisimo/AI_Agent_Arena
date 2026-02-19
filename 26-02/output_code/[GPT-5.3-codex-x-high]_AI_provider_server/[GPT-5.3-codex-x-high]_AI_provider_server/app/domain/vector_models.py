from __future__ import annotations

from pydantic import BaseModel, Field


class VectorRecord(BaseModel):
    id: str
    vector: list[float]
    text: str | None = None
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)


class VectorSearchHit(BaseModel):
    id: str
    score: float
    text: str | None = None
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)
