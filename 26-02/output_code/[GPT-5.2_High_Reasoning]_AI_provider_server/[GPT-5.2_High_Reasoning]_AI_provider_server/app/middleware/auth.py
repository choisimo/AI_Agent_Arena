from __future__ import annotations

from fastapi import Depends, Header

from app.config.settings import get_settings
from app.services.api_key_service import ApiKeyService
from app.utils.errors import AuthError, ForbiddenError


async def require_api_key(
    authorization: str | None = Header(default=None),
    svc: ApiKeyService = Depends(),
) -> None:
    settings = get_settings()
    if not settings.auth_enabled:
        return

    if not authorization or not authorization.lower().startswith("bearer "):
        raise AuthError("Missing API key. Use Authorization: Bearer <API_KEY>")

    provided = authorization[7:].strip()
    if not provided:
        raise AuthError("Missing API key. Use Authorization: Bearer <API_KEY>")

    svc.validate_key(provided)


async def require_admin(x_admin_key: str | None = Header(default=None)) -> None:
    settings = get_settings()

    if settings.admin_master_key is None:
        raise ForbiddenError("Admin API is not configured")

    if not x_admin_key or x_admin_key != settings.admin_master_key:
        raise ForbiddenError("Invalid admin key")
