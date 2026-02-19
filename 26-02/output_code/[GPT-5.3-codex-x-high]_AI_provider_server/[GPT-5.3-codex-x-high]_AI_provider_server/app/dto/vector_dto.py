from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class VectorDocumentUpsert(BaseModel):
    id: str
    vector: list[float]
    text: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class VectorUpsertRequest(BaseModel):
    documents: list[VectorDocumentUpsert] = Field(min_length=1)


class VectorSearchRequest(BaseModel):
    vector: list[float]
    top_k: int = Field(default=5, ge=1, le=100)
    min_score: float | None = None


class VectorSearchResult(BaseModel):
    id: str
    score: float
    text: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
