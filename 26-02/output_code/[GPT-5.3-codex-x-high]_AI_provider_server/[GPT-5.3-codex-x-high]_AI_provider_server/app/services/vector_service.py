from __future__ import annotations

from app.domain.contracts import VectorStore
from app.domain.vector_models import VectorRecord
from app.dto.vector_dto import (
    VectorSearchRequest,
    VectorSearchResult,
    VectorUpsertRequest,
)


class VectorService:
    """Application service for vector index operations."""

    def __init__(self, vector_store: VectorStore):
        self._vector_store = vector_store

    async def upsert(self, request: VectorUpsertRequest) -> int:
        records = [self._to_record(doc) for doc in request.documents]
        return await self._vector_store.upsert(records)

    async def search(self, request: VectorSearchRequest) -> list[VectorSearchResult]:
        hits = await self._vector_store.search(
            vector=request.vector,
            top_k=request.top_k,
            min_score=request.min_score,
        )
        return [
            VectorSearchResult(
                id=hit.id,
                score=hit.score,
                text=hit.text,
                metadata=hit.metadata,
            )
            for hit in hits
        ]

    async def close(self) -> None:
        await self._vector_store.close()

    @staticmethod
    def _to_record(document) -> VectorRecord:
        metadata = {
            str(key): value
            for key, value in document.metadata.items()
            if isinstance(value, (str, int, float, bool))
        }

        return VectorRecord(
            id=document.id,
            vector=document.vector,
            text=document.text,
            metadata=metadata,
        )
