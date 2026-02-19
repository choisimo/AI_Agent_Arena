from typing import Generic, TypeVar, List, Optional
from pydantic import BaseModel

T = TypeVar('T', bound=BaseModel)

class BaseRepository(Generic[T]):
    """
    Base generic repository interface.
    """
    async def get(self, id: str) -> Optional[T]:
        raise NotImplementedError

    async def get_all(self) -> List[T]:
        raise NotImplementedError

    async def create(self, entity: T) -> T:
        raise NotImplementedError

    async def update(self, id: str, entity: T) -> T:
        raise NotImplementedError

    async def delete(self, id: str) -> bool:
        raise NotImplementedError
