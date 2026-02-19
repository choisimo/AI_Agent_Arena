import logging
from typing import Any

from .vector_store import Document, VectorStore

logger = logging.getLogger(__name__)


class VectorManager:
    def __init__(self, store: VectorStore):
        self._store = store

    async def initialize(self) -> None:
        await self._store.initialize()
        logger.info("VectorManager initialized")

    async def close(self) -> None:
        await self._store.close()

    async def add_context(
        self,
        content: str,
        metadata: dict[str, Any],
        embedding: list[float] | None = None,
    ) -> str:
        import uuid
        doc_id = str(uuid.uuid4())
        
        document = Document(
            id=doc_id,
            content=content,
            metadata=metadata,
            embedding=embedding,
        )
        
        await self._store.add_documents([document])
        return doc_id

    async def search_context(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        namespace: str | None = None,
    ) -> list[dict[str, Any]]:
        filter_dict = {"namespace": namespace} if namespace else None
        results = await self._store.search(query_embedding, top_k, filter_dict)
        
        return [
            {
                "id": r.id,
                "content": r.content,
                "metadata": r.metadata,
                "score": r.score,
            }
            for r in results
        ]

    async def delete_context(self, ids: list[str]) -> None:
        await self._store.delete(ids)

    async def get_context(self, ids: list[str]) -> list[dict[str, Any]]:
        documents = await self._store.get(ids)
        return [
            {
                "id": doc.id,
                "content": doc.content,
                "metadata": doc.metadata,
            }
            for doc in documents
        ]

    async def clear_namespace(self, namespace: str) -> None:
        docs = await self._store.search(
            query_embedding=[0.0] * 1536,
            top_k=10000,
            filter={"namespace": namespace},
        )
        if docs:
            await self._store.delete([r.id for r in docs])
