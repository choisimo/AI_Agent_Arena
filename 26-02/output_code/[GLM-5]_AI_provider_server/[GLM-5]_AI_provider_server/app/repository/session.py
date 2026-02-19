"""Session repository for managing conversation sessions."""

import asyncio
from collections import OrderedDict
from dataclasses import asdict
from datetime import datetime
from typing import Any

from app.domain.session import Message, MessageRole, Session, SessionStatus, SessionSummary
from app.repository.base import BaseRepository, InMemoryRepository


class SessionRepository(BaseRepository[Session, str]):
    """Repository for session entities with LRU eviction."""

    def __init__(self, max_sessions: int = 1000) -> None:
        self._sessions: OrderedDict[str, Session] = OrderedDict()
        self._max_sessions = max_sessions
        self._lock = asyncio.Lock()

    async def get_by_id(self, id: str) -> Session | None:
        async with self._lock:
            session = self._sessions.get(id)
            if session:
                # Move to end (most recently used)
                self._sessions.move_to_end(id)
            return session

    async def get_all(self) -> list[Session]:
        async with self._lock:
            return list(self._sessions.values())

    async def save(self, entity: Session) -> Session:
        async with self._lock:
            # Evict oldest if at capacity
            if len(self._sessions) >= self._max_sessions and entity.id not in self._sessions:
                self._sessions.popitem(last=False)

            self._sessions[entity.id] = entity
            self._sessions.move_to_end(entity.id)
            return entity

    async def delete(self, id: str) -> bool:
        async with self._lock:
            if id in self._sessions:
                del self._sessions[id]
                return True
            return False

    async def exists(self, id: str) -> bool:
        async with self._lock:
            return id in self._sessions

    async def get_summaries(
        self, status: SessionStatus | None = None, limit: int = 100
    ) -> list[SessionSummary]:
        """Get session summaries with optional filtering."""
        async with self._lock:
            sessions = list(self._sessions.values())

            if status:
                sessions = [s for s in sessions if s.status == status]

            # Sort by updated_at descending
            sessions.sort(key=lambda s: s.updated_at, reverse=True)

            return [SessionSummary.from_session(s) for s in sessions[:limit]]

    async def create(self, title: str = "New Session", **kwargs: Any) -> Session:
        """Create a new session."""
        session = Session(title=title, **kwargs)
        return await self.save(session)

    async def add_message(
        self, session_id: str, role: MessageRole, content: str
    ) -> Message | None:
        """Add a message to a session."""
        session = await self.get_by_id(session_id)
        if not session:
            return None

        message = Message.from_text(role, content)
        session.add_message(message)
        await self.save(session)
        return message

    async def set_status(self, session_id: str, status: SessionStatus) -> bool:
        """Set session status."""
        session = await self.get_by_id(session_id)
        if not session:
            return False

        session.set_status(status)
        await self.save(session)
        return True

    async def count(self) -> int:
        """Get total session count."""
        async with self._lock:
            return len(self._sessions)

    async def clear(self) -> None:
        """Clear all sessions."""
        async with self._lock:
            self._sessions.clear()


# Singleton instance
_repository_instance: SessionRepository | None = None


def get_session_repository() -> SessionRepository:
    """Get the session repository singleton."""
    global _repository_instance
    if _repository_instance is None:
        _repository_instance = SessionRepository()
    return _repository_instance
