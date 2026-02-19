"""Base repository interface and implementations."""

from abc import ABC, abstractmethod
from typing import Any, Generic, TypeVar

T = TypeVar("T")
ID = TypeVar("ID")


class BaseRepository(ABC, Generic[T, ID]):
    """Abstract base repository interface."""

    @abstractmethod
    async def get_by_id(self, id: ID) -> T | None:
        """Get entity by ID."""
        ...

    @abstractmethod
    async def get_all(self) -> list[T]:
        """Get all entities."""
        ...

    @abstractmethod
    async def save(self, entity: T) -> T:
        """Save entity."""
        ...

    @abstractmethod
    async def delete(self, id: ID) -> bool:
        """Delete entity by ID."""
        ...

    @abstractmethod
    async def exists(self, id: ID) -> bool:
        """Check if entity exists."""
        ...


class InMemoryRepository(BaseRepository[T, ID]):
    """In-memory repository implementation for caching and testing."""

    def __init__(self) -> None:
        self._data: dict[str, T] = {}

    async def get_by_id(self, id: ID) -> T | None:
        return self._data.get(str(id))

    async def get_all(self) -> list[T]:
        return list(self._data.values())

    async def save(self, entity: T) -> T:
        entity_id = str(getattr(entity, "id", id(entity)))
        self._data[entity_id] = entity
        return entity

    async def delete(self, id: ID) -> bool:
        key = str(id)
        if key in self._data:
            del self._data[key]
            return True
        return False

    async def exists(self, id: ID) -> bool:
        return str(id) in self._data

    async def clear(self) -> None:
        """Clear all data."""
        self._data.clear()

    async def count(self) -> int:
        """Get count of entities."""
        return len(self._data)


class CacheRepository(BaseRepository[T, ID]):
    """Repository with caching layer."""

    def __init__(self, delegate: BaseRepository[T, ID], ttl: int = 3600) -> None:
        self._delegate = delegate
        self._cache: dict[str, tuple[T, float]] = {}
        self._ttl = ttl

    async def get_by_id(self, id: ID) -> T | None:
        import time

        key = str(id)
        cached = self._cache.get(key)

        if cached:
            entity, timestamp = cached
            if time.time() - timestamp < self._ttl:
                return entity

        entity = await self._delegate.get_by_id(id)
        if entity:
            self._cache[key] = (entity, time.time())
        return entity

    async def get_all(self) -> list[T]:
        return await self._delegate.get_all()

    async def save(self, entity: T) -> T:
        import time

        result = await self._delegate.save(entity)
        entity_id = str(getattr(entity, "id", id(entity)))
        self._cache[entity_id] = (result, time.time())
        return result

    async def delete(self, id: ID) -> bool:
        key = str(id)
        result = await self._delegate.delete(id)
        if result:
            self._cache.pop(key, None)
        return result

    async def exists(self, id: ID) -> bool:
        return await self._delegate.exists(id)

    async def invalidate(self, id: ID) -> None:
        """Invalidate cache for an entity."""
        self._cache.pop(str(id), None)

    async def invalidate_all(self) -> None:
        """Invalidate all cache."""
        self._cache.clear()
