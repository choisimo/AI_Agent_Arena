"""Vector store factory."""
from __future__ import annotations

from functools import lru_cache

from ...config import get_settings
from .base import BaseVectorStore


@lru_cache(maxsize=1)
def create_vector_store() -> BaseVectorStore | None:
    settings = get_settings()
    if not settings.vector_db.enabled:
        return None

    db_type = (settings.vector_db.type or "").lower()

    if db_type == "qdrant":
        from .qdrant_store import QdrantVectorStore
        return QdrantVectorStore(
            url=settings.vector_db.url or "http://localhost:6333",
            api_key=settings.vector_db.api_key,
            collection=settings.vector_db.collection,
        )

    raise NotImplementedError(
        f"Vector DB type '{db_type}' is not supported. "
        "Supported types: qdrant"
    )
