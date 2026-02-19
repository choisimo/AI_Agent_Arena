"""Qdrant vector store implementation."""
from __future__ import annotations

import logging
from typing import Any

from .base import BaseVectorStore, VectorDocument, VectorSearchResult

logger = logging.getLogger(__name__)


class QdrantVectorStore(BaseVectorStore):
    """
    Qdrant vector store connector.
    Requires: pip install 'ai-provider-server[vectordb]'
    """

    def __init__(self, url: str, api_key: str | None, collection: str) -> None:
        self._url = url
        self._api_key = api_key
        self._collection = collection
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                from qdrant_client import QdrantClient
                self._client = QdrantClient(
                    url=self._url,
                    api_key=self._api_key,
                )
            except ImportError:
                raise ImportError(
                    "qdrant-client not installed. "
                    "Install with: pip install 'ai-provider-server[vectordb]'"
                )
        return self._client

    async def upsert(self, documents: list[VectorDocument]) -> None:
        from qdrant_client.models import PointStruct
        client = self._get_client()
        points = []
        for doc in documents:
            if doc.embedding is None:
                logger.warning(f"Document {doc.id} has no embedding, skipping.")
                continue
            points.append(PointStruct(
                id=doc.id,
                vector=doc.embedding,
                payload={"content": doc.content, **doc.metadata},
            ))
        if points:
            client.upsert(collection_name=self._collection, points=points)

    async def search(
        self,
        query: str,
        top_k: int = 5,
        filter: dict[str, Any] | None = None,
    ) -> list[VectorSearchResult]:
        logger.warning("QdrantVectorStore.search requires an embedding model. Returning empty.")
        return []

    async def delete(self, ids: list[str]) -> None:
        from qdrant_client.models import PointIdsList
        client = self._get_client()
        client.delete(
            collection_name=self._collection,
            points_selector=PointIdsList(points=ids),
        )

    async def close(self) -> None:
        if self._client:
            self._client.close()
            self._client = None
