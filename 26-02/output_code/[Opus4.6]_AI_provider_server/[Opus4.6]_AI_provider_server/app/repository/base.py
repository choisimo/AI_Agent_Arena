from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Generic, TypeVar

T = TypeVar("T")


class BaseRepository(ABC, Generic[T]):
    """Abstract base for all repositories."""

    @abstractmethod
    async def get(self, id: str) -> T | None:
        ...

    @abstractmethod
    async def get_all(self) -> dict[str, T]:
        ...

    @abstractmethod
    async def save(self, id: str, entity: T) -> None:
        ...

    @abstractmethod
    async def delete(self, id: str) -> bool:
        ...

    @abstractmethod
    async def close(self) -> None:
        ...
