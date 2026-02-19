"""Base Vector DB interface."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Document:
    """Document for vector storage."""

    id: str
    content: str
    embedding: list[float] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "id": self.id,
            "content": self.content,
            "embedding": self.embedding,
            "metadata": self.metadata,
        }


@dataclass
class SearchResult:
    """Search result from vector query."""

    id: str
    content: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseVectorDB(ABC):
    """Abstract base for vector database implementations."""

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the vector database connection."""
        ...

    @abstractmethod
    async def close(self) -> None:
        """Close the vector database connection."""
        ...

    @abstractmethod
    async def create_collection(self, name: str, dimension: int = 1536) -> None:
        """Create a new collection."""
        ...

    @abstractmethod
    async def delete_collection(self, name: str) -> None:
        """Delete a collection."""
        ...

    @abstractmethod
    async def insert(
        self,
        collection: str,
        documents: list[Document],
    ) -> list[str]:
        """Insert documents into a collection."""
        ...

    @abstractmethod
    async def search(
        self,
        collection: str,
        query_embedding: list[float],
        top_k: int = 10,
        filter: dict[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Search for similar documents."""
        ...

    @abstractmethod
    async def delete(self, collection: str, ids: list[str]) -> None:
        """Delete documents by IDs."""
        ...

    @abstractmethod
    async def get(self, collection: str, id: str) -> Document | None:
        """Get a document by ID."""
        ...


class InMemoryVectorDB(BaseVectorDB):
    """In-memory vector database for testing and simple use cases."""

    def __init__(self) -> None:
        self._collections: dict[str, dict[str, Document]] = {}

    async def initialize(self) -> None:
        pass

    async def close(self) -> None:
        self._collections.clear()

    async def create_collection(self, name: str, dimension: int = 1536) -> None:
        if name not in self._collections:
            self._collections[name] = {}

    async def delete_collection(self, name: str) -> None:
        self._collections.pop(name, None)

    async def insert(
        self,
        collection: str,
        documents: list[Document],
    ) -> list[str]:
        if collection not in self._collections:
            await self.create_collection(collection)

        ids = []
        for doc in documents:
            self._collections[collection][doc.id] = doc
            ids.append(doc.id)
        return ids

    async def search(
        self,
        collection: str,
        query_embedding: list[float],
        top_k: int = 10,
        filter: dict[str, Any] | None = None,
    ) -> list[SearchResult]:
        if collection not in self._collections:
            return []

        results = []
        for doc in self._collections[collection].values():
            if filter:
                if not all(doc.metadata.get(k) == v for k, v in filter.items()):
                    continue

            score = self._cosine_similarity(query_embedding, doc.embedding)
            results.append(SearchResult(
                id=doc.id,
                content=doc.content,
                score=score,
                metadata=doc.metadata,
            ))

        results.sort(key=lambda x: x.score, reverse=True)
        return results[:top_k]

    async def delete(self, collection: str, ids: list[str]) -> None:
        if collection in self._collections:
            for id in ids:
                self._collections[collection].pop(id, None)

    async def get(self, collection: str, id: str) -> Document | None:
        if collection in self._collections:
            return self._collections[collection].get(id)
        return None

    def _cosine_similarity(self, a: list[float], b: list[float]) -> float:
        """Calculate cosine similarity between two vectors."""
        if not a or not b:
            return 0.0

        dot_product = sum(x * y for x, y in zip(a, b))
        norm_a = sum(x * x for x in a) ** 0.5
        norm_b = sum(x * x for x in b) ** 0.5

        if norm_a == 0 or norm_b == 0:
            return 0.0

        return dot_product / (norm_a * norm_b)
