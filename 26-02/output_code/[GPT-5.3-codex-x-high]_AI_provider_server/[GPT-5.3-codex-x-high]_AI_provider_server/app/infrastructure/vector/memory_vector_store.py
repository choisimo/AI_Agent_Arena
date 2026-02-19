from __future__ import annotations

from collections.abc import Sequence
from math import sqrt

from app.domain.vector_models import VectorRecord, VectorSearchHit


class MemoryVectorStore:
    """Simple in-memory vector store backend."""

    def __init__(self, dimension: int):
        self._dimension = dimension
        self._records: dict[str, VectorRecord] = {}

    async def upsert(self, documents: Sequence[VectorRecord]) -> int:
        inserted = 0
        for doc in documents:
            self._validate_dimension(doc.vector)
            self._records[doc.id] = doc
            inserted += 1
        return inserted

    async def search(
        self,
        vector: Sequence[float],
        top_k: int,
        min_score: float | None = None,
    ) -> list[VectorSearchHit]:
        self._validate_dimension(vector)

        scores: list[tuple[float, VectorRecord]] = []
        for record in self._records.values():
            score = self._cosine_similarity(vector, record.vector)
            if min_score is not None and score < min_score:
                continue
            scores.append((score, record))

        scores.sort(key=lambda item: item[0], reverse=True)

        return [
            VectorSearchHit(
                id=record.id,
                score=score,
                text=record.text,
                metadata=record.metadata,
            )
            for score, record in scores[:top_k]
        ]

    async def close(self) -> None:
        self._records.clear()

    def _validate_dimension(self, vector: Sequence[float]) -> None:
        if len(vector) != self._dimension:
            raise ValueError(
                f"Vector dimension mismatch: expected {self._dimension}, got {len(vector)}"
            )

    @staticmethod
    def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b, strict=True))
        norm_a = sqrt(sum(x * x for x in a))
        norm_b = sqrt(sum(y * y for y in b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)
