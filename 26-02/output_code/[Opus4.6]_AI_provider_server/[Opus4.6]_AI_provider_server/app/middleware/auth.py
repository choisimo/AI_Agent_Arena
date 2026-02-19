from __future__ import annotations

from typing import Any

from fastapi import Depends, Header, HTTPException

from app.config import get_settings
from app.domain.exceptions import AuthenticationError
from app.domain.models import ApiKeyEntity
from app.service.auth_service import get_auth_service


def _extract_bearer(authorization: str | None = Header(default=None)) -> str | None:
    if not authorization:
        return None
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return authorization.strip()


async def auth_dependency(
    token: str | None = Depends(_extract_bearer),
) -> ApiKeyEntity | None:
    """FastAPI dependency for API key authentication.

    Returns None when auth is disabled, otherwise validates the bearer token.
    """
    settings = get_settings()
    if not settings.auth.enabled:
        return None
    try:
        service = get_auth_service()
        return await service.authenticate(token)
    except AuthenticationError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


async def admin_auth_dependency(
    token: str | None = Depends(_extract_bearer),
) -> bool:
    """FastAPI dependency for admin authentication."""
    try:
        service = get_auth_service()
        return await service.authenticate_admin(token)
    except AuthenticationError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
