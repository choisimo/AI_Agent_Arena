from __future__ import annotations

import logging
import time
from typing import Any

from app.domain.models import SessionEntity
from app.repository.base import BaseRepository

logger = logging.getLogger(__name__)


class SessionStore(BaseRepository[SessionEntity]):
    """In-memory session store. Can be extended with Redis backend."""

    def __init__(self) -> None:
        self._sessions: dict[str, SessionEntity] = {}

    async def get(self, id: str) -> SessionEntity | None:
        return self._sessions.get(id)

    async def get_all(self) -> dict[str, SessionEntity]:
        return dict(self._sessions)

    async def save(self, id: str, entity: SessionEntity) -> None:
        entity.updated_at = time.time()
        self._sessions[id] = entity

    async def delete(self, id: str) -> bool:
        if id in self._sessions:
            del self._sessions[id]
            return True
        return False

    async def close(self) -> None:
        self._sessions.clear()


_store_instance: SessionStore | None = None


def get_session_store() -> SessionStore:
    global _store_instance
    if _store_instance is None:
        _store_instance = SessionStore()
    return _store_instance
