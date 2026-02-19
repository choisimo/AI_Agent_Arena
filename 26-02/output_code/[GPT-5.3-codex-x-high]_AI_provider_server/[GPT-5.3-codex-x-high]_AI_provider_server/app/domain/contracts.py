from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from app.domain.vector_models import VectorRecord, VectorSearchHit


class VectorStore(Protocol):
    async def upsert(self, documents: Sequence[VectorRecord]) -> int:
        """Insert or update vector documents."""

    async def search(
        self,
        vector: Sequence[float],
        top_k: int,
        min_score: float | None = None,
    ) -> list[VectorSearchHit]:
        """Search nearest vectors."""

    async def close(self) -> None:
        """Close resources held by vector store."""
