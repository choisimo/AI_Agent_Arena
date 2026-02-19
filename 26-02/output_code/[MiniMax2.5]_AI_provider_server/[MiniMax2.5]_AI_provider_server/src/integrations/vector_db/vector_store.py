import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class Document:
    id: str
    content: str
    metadata: dict[str, Any]
    embedding: list[float] | None = None


@dataclass
class SearchResult:
    id: str
    content: str
    metadata: dict[str, Any]
    score: float


class VectorStore(ABC):
    @abstractmethod
    async def initialize(self) -> None:
        pass

    @abstractmethod
    async def close(self) -> None:
        pass

    @abstractmethod
    async def add_documents(self, documents: list[Document]) -> list[str]:
        pass

    @abstractmethod
    async def search(self, query_embedding: list[float], top_k: int = 5, filter: dict[str, Any] | None = None) -> list[SearchResult]:
        pass

    @abstractmethod
    async def delete(self, ids: list[str]) -> None:
        pass

    @abstractmethod
    async def get(self, ids: list[str]) -> list[Document]:
        pass


class InMemoryVectorStore(VectorStore):
    def __init__(self):
        self._documents: dict[str, Document] = {}

    async def initialize(self) -> None:
        pass

    async def close(self) -> None:
        self._documents.clear()

    async def add_documents(self, documents: list[Document]) -> list[str]:
        ids = []
        for doc in documents:
            self._documents[doc.id] = doc
            ids.append(doc.id)
        return ids

    async def search(self, query_embedding: list[float], top_k: int = 5, filter: dict[str, Any] | None = None) -> list[SearchResult]:
        results = []
        for doc in self._documents.values():
            if filter:
                match = all(doc.metadata.get(k) == v for k, v in filter.items())
                if not match:
                    continue
            
            score = self._cosine_similarity(query_embedding, doc.embedding) if doc.embedding else 0.0
            results.append(SearchResult(
                id=doc.id,
                content=doc.content,
                metadata=doc.metadata,
                score=score,
            ))
        
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:top_k]

    def _cosine_similarity(self, a: list[float], b: list[float]) -> float:
        dot_product = sum(x * y for x, y in zip(a, b))
        magnitude_a = sum(x * x for x in a) ** 0.5
        magnitude_b = sum(x * x for x in b) ** 0.5
        if magnitude_a == 0 or magnitude_b == 0:
            return 0.0
        return dot_product / (magnitude_a * magnitude_b)

    async def delete(self, ids: list[str]) -> None:
        for id in ids:
            self._documents.pop(id, None)

    async def get(self, ids: list[str]) -> list[Document]:
        return [self._documents[id] for id in ids if id in self._documents]


class QdrantVectorStore(VectorStore):
    def __init__(self, host: str = "localhost", port: int = 6333, collection: str = "default"):
        self.host = host
        self.port = port
        self.collection = collection
        self._client = None

    async def initialize(self) -> None:
        try:
            from qdrant_client import AsyncQdrantClient
            self._client = AsyncQdrantClient(host=self.host, port=self.port)
            logger.info(f"Connected to Qdrant at {self.host}:{self.port}")
        except ImportError:
            logger.warning("qdrant-client not installed, using in-memory fallback")
            self._client = InMemoryVectorStore()

    async def close(self) -> None:
        if self._client and hasattr(self._client, "close"):
            await self._client.close()

    async def add_documents(self, documents: list[Document]) -> list[str]:
        if isinstance(self._client, InMemoryVectorStore):
            return await self._client.add_documents(documents)
        
        from qdrant_client.models import PointStruct
        points = [
            PointStruct(
                id=doc.id,
                vector=doc.embedding or [],
                payload={"content": doc.content, "metadata": doc.metadata},
            )
            for doc in documents
        ]
        await self._client.upsert(collection_name=self.collection, points=points)
        return [doc.id for doc in documents]

    async def search(self, query_embedding: list[float], top_k: int = 5, filter: dict[str, Any] | None = None) -> list[SearchResult]:
        if isinstance(self._client, InMemoryVectorStore):
            return await self._client.search(query_embedding, top_k, filter)
        
        from qdrant_client.models import Filter, FieldCondition, Match
        search_filter = None
        if filter:
            search_filter = Filter(
                must=[FieldCondition(key=f"metadata.{k}", match=Match(value=v)) for k, v in filter.items()]
            )
        
        results = await self._client.search(
            collection_name=self.collection,
            query_vector=query_embedding,
            limit=top_k,
            query_filter=search_filter,
        )
        
        return [
            SearchResult(
                id=str(r.id),
                content=r.payload.get("content", ""),
                metadata=r.payload.get("metadata", {}),
                score=r.score,
            )
            for r in results
        ]

    async def delete(self, ids: list[str]) -> None:
        if isinstance(self._client, InMemoryVectorStore):
            await self._client.delete(ids)
        else:
            await self._client.delete(collection_name=self.collection, points_selector=ids)

    async def get(self, ids: list[str]) -> list[Document]:
        if isinstance(self._client, InMemoryVectorStore):
            return await self._client.get(ids)
        
        results = await self._client.retrieve(collection_name=self.collection, ids=ids)
        return [
            Document(
                id=r.id,
                content=r.payload.get("content", ""),
                metadata=r.payload.get("metadata", {}),
            )
            for r in results
        ]


class PineconeVectorStore(VectorStore):
    def __init__(self, api_key: str, environment: str = "us-west1", index: str = "default"):
        self.api_key = api_key
        self.environment = environment
        self.index_name = index
        self._client = None

    async def initialize(self) -> None:
        try:
            from pinecone import Pinecone
            self._client = Pinecone(api_key=self.api_key)
            self._index = self._client.Index(self.index_name)
            logger.info(f"Connected to Pinecone index: {self.index_name}")
        except ImportError:
            logger.warning("pinecone not installed, using in-memory fallback")
            self._client = InMemoryVectorStore()

    async def close(self) -> None:
        pass

    async def add_documents(self, documents: list[Document]) -> list[str]:
        if isinstance(self._client, InMemoryVectorStore):
            return await self._client.add_documents(documents)
        
        vectors = [
            {
                "id": doc.id,
                "values": doc.embedding or [],
                "metadata": {"content": doc.content, **doc.metadata},
            }
            for doc in documents
        ]
        self._index.upsert(vectors=vectors)
        return [doc.id for doc in documents]

    async def search(self, query_embedding: list[float], top_k: int = 5, filter: dict[str, Any] | None = None) -> list[SearchResult]:
        if isinstance(self._client, InMemoryVectorStore):
            return await self._client.search(query_embedding, top_k, filter)
        
        results = self._index.query(
            vector=query_embedding,
            top_k=top_k,
            filter=filter,
            include_metadata=True,
        )
        
        return [
            SearchResult(
                id=r.id,
                content=r.metadata.get("content", ""),
                metadata={k: v for k, v in r.metadata.items() if k != "content"},
                score=r.score,
            )
            for r in results.matches
        ]

    async def delete(self, ids: list[str]) -> None:
        if not isinstance(self._client, InMemoryVectorStore):
            self._index.delete(ids=ids)

    async def get(self, ids: list[str]) -> list[Document]:
        if isinstance(self._client, InMemoryVectorStore):
            return await self._client.get(ids)
        
        results = self._index.fetch(ids=ids)
        return [
            Document(
                id=vid,
                content=v.metadata.get("content", ""),
                metadata={k: v for k, v in v.metadata.items() if k != "content"},
                embedding=v.values,
            )
            for vid, v in results.vectors.items()
        ]
