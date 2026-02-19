from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from app.adapter.opencode_adapter import get_opencode_adapter
from app.domain.exceptions import NotFoundError

logger = logging.getLogger(__name__)


@dataclass
class SessionResolution:
    session_id: str
    is_new: bool
    original_session_id: str | None = None


class SessionService:
    """Handles session lifecycle: creation, validation, resolution."""

    def __init__(self) -> None:
        self._adapter = get_opencode_adapter()

    async def resolve_session(
        self,
        session_id: str | None = None,
        title: str = "Auto Session",
        create_if_invalid: bool = True,
    ) -> SessionResolution:
        if not session_id:
            result = await self._create_new_session(title)
            return result

        # Validate existing session
        try:
            await self._adapter.get_session(session_id)
            return SessionResolution(session_id=session_id, is_new=False)
        except Exception as err:
            if self._is_not_found(err) and create_if_invalid:
                logger.info("Invalid session '%s', creating new", session_id)
                result = await self._create_new_session(title)
                result.original_session_id = session_id
                return result
            if self._is_not_found(err):
                raise NotFoundError("Session", session_id)
            raise

    async def create(self, title: str = "New Session") -> dict[str, Any]:
        return await self._adapter.create_session(title)

    async def get(self, session_id: str) -> dict[str, Any]:
        return await self._adapter.get_session(session_id)

    async def list_all(self) -> list[dict[str, Any]]:
        return await self._adapter.list_sessions()

    async def delete(self, session_id: str) -> dict[str, Any]:
        return await self._adapter.delete_session(session_id)

    async def abort(self, session_id: str) -> dict[str, Any]:
        return await self._adapter.abort_session(session_id)

    async def get_messages(self, session_id: str) -> list[dict[str, Any]]:
        return await self._adapter.get_session_messages(session_id)

    async def _create_new_session(self, title: str) -> SessionResolution:
        session = await self._adapter.create_session(title)
        session_id = session.get("id", session.get("sessionId", ""))
        logger.info("New session created: %s", session_id)
        return SessionResolution(session_id=session_id, is_new=True)

    @staticmethod
    def _is_not_found(err: Exception) -> bool:
        status = getattr(err, "status_code", None)
        if status in (400, 404, 500):
            return True
        msg = str(err).lower()
        return any(p in msg for p in ("not found", "invalid", "upstream request failed"))


_service_instance: SessionService | None = None


def get_session_service() -> SessionService:
    global _service_instance
    if _service_instance is None:
        _service_instance = SessionService()
    return _service_instance
