"""Abstract Vector Store interface."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class VectorDocument:
    id: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    embedding: list[float] | None = None


@dataclass
class VectorSearchResult:
    document: VectorDocument
    score: float


class BaseVectorStore(ABC):
    """Abstract interface for vector store backends."""

    @abstractmethod
    async def upsert(self, documents: list[VectorDocument]) -> None:
        """Insert or update documents in the store."""
        ...

    @abstractmethod
    async def search(
        self,
        query: str,
        top_k: int = 5,
        filter: dict[str, Any] | None = None,
    ) -> list[VectorSearchResult]:
        """Search for similar documents."""
        ...

    @abstractmethod
    async def delete(self, ids: list[str]) -> None:
        """Delete documents by ID."""
        ...

    @abstractmethod
    async def close(self) -> None:
        """Release resources."""
        ...
