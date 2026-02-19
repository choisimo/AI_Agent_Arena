"""Authentication middleware: API key extraction and validation."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..config import get_settings
from ..domain.entities import ApiKey
from ..domain.exceptions import AuthError
from ..services.auth_service import get_auth_service

logger = logging.getLogger(__name__)

_bearer_scheme = HTTPBearer(auto_error=False)


def get_api_key_from_request(request: Request) -> str | None:
    """Extract API key from Authorization header, x-api-key header, or query param."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()

    api_key_header = request.headers.get("x-api-key", "")
    if api_key_header:
        return api_key_header.strip()

    api_key_query = request.query_params.get("api_key", "")
    if api_key_query:
        return api_key_query.strip()

    return None


async def require_api_key(request: Request) -> ApiKey:
    """
    FastAPI dependency: validates the API key from the request.
    Raises HTTP 401 if auth is enabled and key is invalid.
    """
    settings = get_settings()

    if not settings.auth.auth_enabled:
        return _anonymous_key()

    raw_key = get_api_key_from_request(request)
    if not raw_key:
        raise HTTPException(status_code=401, detail="API key required.")

    try:
        auth_service = get_auth_service()
        key = await auth_service.validate_key(raw_key)
        request.state.api_key = key
        return key
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


async def require_admin(request: Request) -> None:
    """
    FastAPI dependency: validates the admin master key.
    """
    settings = get_settings()
    if not settings.auth.admin_master_key:
        raise HTTPException(status_code=503, detail="Admin API not configured.")

    raw_key = get_api_key_from_request(request)
    if not raw_key or raw_key != settings.auth.admin_master_key:
        raise HTTPException(status_code=401, detail="Invalid admin key.")


def _anonymous_key() -> ApiKey:
    """Return a permissive anonymous key when auth is disabled."""
    from ..domain.value_objects import RateLimit
    return ApiKey(
        id="anonymous",
        prefix="anon",
        name="Anonymous",
        owner_id="anonymous",
        status="active",
        rate_limit=RateLimit(requests_per_minute=9999, tokens_per_minute=9_999_999, requests_per_day=9_999_999),
    )


class AuthMiddleware:
    """Optional ASGI middleware for request-level auth logging."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        await self.app(scope, receive, send)
