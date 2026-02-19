"""
Session Service: manages AI conversation sessions via the OpenCode provider.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from ..domain.exceptions import NotFoundError
from ..providers.factory import create_provider_chain
from ..providers.opencode import OpenCodeProvider

logger = logging.getLogger(__name__)


@dataclass
class SessionResolution:
    session_id: str
    is_new: bool
    original_session_id: str | None = None


class SessionService:
    """
    Manages OpenCode session lifecycle:
    - resolve (validate existing or create new)
    - create, get, list, delete, abort
    - get messages
    """

    def __init__(self, opencode: OpenCodeProvider) -> None:
        self._opencode = opencode

    async def resolve(
        self,
        session_id: str | None,
        title: str = "Auto Session",
        create_if_invalid: bool = True,
    ) -> SessionResolution:
        if not session_id:
            logger.debug("No session_id provided, creating new session.")
            session = await self._opencode.create_session(title)
            return SessionResolution(session_id=session["id"], is_new=True)

        try:
            await self._opencode.get_session(session_id)
            return SessionResolution(session_id=session_id, is_new=False)
        except Exception as exc:
            if self._is_not_found(exc):
                if create_if_invalid:
                    logger.info(f"Session '{session_id}' not found, creating new one.")
                    session = await self._opencode.create_session(title)
                    return SessionResolution(
                        session_id=session["id"],
                        is_new=True,
                        original_session_id=session_id,
                    )
                raise NotFoundError("Session", session_id) from exc
            raise

    async def create(self, title: str = "New Session") -> dict[str, Any]:
        return await self._opencode.create_session(title)

    async def get(self, session_id: str) -> dict[str, Any]:
        return await self._opencode.get_session(session_id)

    async def list_sessions(self) -> list[dict[str, Any]]:
        data = await self._opencode._request("GET", "/session")
        if isinstance(data, list):
            return data
        return data.get("sessions", [])

    async def delete(self, session_id: str) -> dict[str, Any]:
        return await self._opencode.delete_session(session_id)

    async def abort(self, session_id: str) -> dict[str, Any]:
        return await self._opencode.abort_session(session_id)

    async def get_messages(self, session_id: str) -> list[dict[str, Any]]:
        return await self._opencode.get_session_messages(session_id)

    @staticmethod
    def _is_not_found(exc: Exception) -> bool:
        msg = str(exc).lower()
        status = getattr(exc, "status_code", None)
        return (
            status in (400, 404, 500)
            or isinstance(exc, NotFoundError)
            or any(k in msg for k in ("not found", "invalid", "upstream request failed"))
        )


@lru_cache(maxsize=1)
def get_session_service() -> SessionService:
    from ..providers.factory import create_provider_chain
    from ..config import get_settings
    settings = get_settings()
    from ..domain.enums import AuthMethod, ProviderType
    from ..domain.value_objects import ProviderCredential
    from ..providers.opencode import OpenCodeProvider
    cred = ProviderCredential(
        provider_type=ProviderType.OPENCODE,
        auth_method=AuthMethod.NO_AUTH,
        base_url=settings.opencode.base_url,
    )
    opencode = OpenCodeProvider(cred)
    return SessionService(opencode)
