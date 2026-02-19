from __future__ import annotations

from app.config.settings import Settings
from app.domain.contracts import VectorStore
from app.infrastructure.vector.memory_vector_store import MemoryVectorStore
from app.infrastructure.vector.qdrant_vector_store import QdrantVectorStore


def create_vector_store(settings: Settings) -> VectorStore:
    if settings.vector_backend == "memory":
        return MemoryVectorStore(dimension=settings.vector_dimension)
    if settings.vector_backend == "qdrant":
        return QdrantVectorStore(settings)

    # Guarded by Settings validator, but keep defensive fallback.
    raise ValueError(f"Unsupported vector backend: {settings.vector_backend}")
