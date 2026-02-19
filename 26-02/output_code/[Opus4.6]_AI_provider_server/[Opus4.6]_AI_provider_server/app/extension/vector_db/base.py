from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)


class VectorDBClient(ABC):
    """Abstract base for vector database integrations.

    Supports pluggable backends (ChromaDB, Pinecone, Qdrant, etc.)
    for RAG (Retrieval-Augmented Generation) workflows.
    """

    @abstractmethod
    async def store(self, collection: str, documents: list[str], metadata: list[dict[str, Any]] | None = None) -> list[str]:
        """Store documents and return their IDs."""
        ...

    @abstractmethod
    async def query(self, collection: str, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        """Query similar documents."""
        ...

    @abstractmethod
    async def delete(self, collection: str, ids: list[str]) -> bool:
        ...

    @abstractmethod
    async def close(self) -> None:
        ...


class NoOpVectorDBClient(VectorDBClient):
    """No-op implementation when vector DB is disabled."""

    async def store(self, collection: str, documents: list[str], metadata: list[dict[str, Any]] | None = None) -> list[str]:
        logger.debug("Vector DB disabled, skipping store")
        return []

    async def query(self, collection: str, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        logger.debug("Vector DB disabled, skipping query")
        return []

    async def delete(self, collection: str, ids: list[str]) -> bool:
        return True

    async def close(self) -> None:
        pass


class ChromaDBClient(VectorDBClient):
    """ChromaDB integration (requires chromadb package)."""

    def __init__(self, url: str = "", collection_name: str = "default") -> None:
        self._url = url
        self._collection_name = collection_name
        self._client: Any = None

    async def _get_client(self) -> Any:
        if self._client is None:
            try:
                import chromadb
                if self._url:
                    self._client = chromadb.HttpClient(host=self._url)
                else:
                    self._client = chromadb.Client()
            except ImportError:
                raise RuntimeError("chromadb package required: pip install ai-provider-server[vector]")
        return self._client

    async def store(self, collection: str, documents: list[str], metadata: list[dict[str, Any]] | None = None) -> list[str]:
        client = await self._get_client()
        col = client.get_or_create_collection(collection)
        import uuid
        ids = [str(uuid.uuid4()) for _ in documents]
        col.add(documents=documents, ids=ids, metadatas=metadata)
        return ids

    async def query(self, collection: str, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        client = await self._get_client()
        col = client.get_or_create_collection(collection)
        results = col.query(query_texts=[query], n_results=top_k)
        return [
            {"id": id_, "document": doc, "distance": dist}
            for id_, doc, dist in zip(
                results["ids"][0],
                results["documents"][0],
                results["distances"][0] if results.get("distances") else [0] * len(results["ids"][0]),
            )
        ]

    async def delete(self, collection: str, ids: list[str]) -> bool:
        client = await self._get_client()
        col = client.get_or_create_collection(collection)
        col.delete(ids=ids)
        return True

    async def close(self) -> None:
        self._client = None


_client_instance: VectorDBClient | None = None


def get_vector_db_client() -> VectorDBClient:
    global _client_instance
    if _client_instance is None:
        settings = get_settings()
        if not settings.vector_db.enabled:
            _client_instance = NoOpVectorDBClient()
        elif settings.vector_db.provider == "chroma":
            _client_instance = ChromaDBClient(
                url=settings.vector_db.url,
                collection_name=settings.vector_db.collection,
            )
        else:
            logger.warning("Unknown vector DB provider: %s, using no-op", settings.vector_db.provider)
            _client_instance = NoOpVectorDBClient()
    return _client_instance
