from __future__ import annotations

import logging
import time
import uuid
from typing import Any

from app.config import get_settings
from app.domain.exceptions import AuthenticationError
from app.domain.models import ApiKeyEntity
from app.repository.api_key_store import get_api_key_store
from app.util.crypto import generate_api_key, hash_key

logger = logging.getLogger(__name__)


class AuthService:
    """Handles API key authentication and management."""

    def __init__(self) -> None:
        self._store = get_api_key_store()

    async def initialize(self) -> None:
        await self._store.load()

    async def authenticate(self, bearer_token: str | None) -> ApiKeyEntity | None:
        settings = get_settings()
        if not settings.auth.enabled:
            return None

        if not bearer_token:
            raise AuthenticationError("API key required")

        key_hash = hash_key(bearer_token, settings.auth.hash_algorithm)
        entity = await self._store.get_by_hash(key_hash)

        if not entity:
            raise AuthenticationError("Invalid API key")
        if not entity.is_active:
            raise AuthenticationError("API key is disabled")

        return entity

    async def authenticate_admin(self, bearer_token: str | None) -> bool:
        settings = get_settings()
        if not settings.auth.admin_master_key:
            raise AuthenticationError("Admin API not configured")
        if not bearer_token:
            raise AuthenticationError("Admin key required")
        if bearer_token != settings.auth.admin_master_key:
            raise AuthenticationError("Invalid admin key")
        return True

    async def create_key(self, name: str = "") -> dict[str, str]:
        settings = get_settings()
        raw_key = generate_api_key()
        key_hash = hash_key(raw_key, settings.auth.hash_algorithm)
        key_id = str(uuid.uuid4())

        entity = ApiKeyEntity(
            id=key_id,
            key_hash=key_hash,
            name=name,
            created_at=time.time(),
            rate_limit_rpm=settings.auth.default_rpm,
            rate_limit_tpm=settings.auth.default_tpm,
            rate_limit_rpd=settings.auth.default_rpd,
        )
        await self._store.save(key_id, entity)
        logger.info("API key created: %s (%s)", key_id, name)

        return {"id": key_id, "key": raw_key, "name": name}

    async def revoke_key(self, key_id: str) -> bool:
        entity = await self._store.get(key_id)
        if not entity:
            return False
        entity.is_active = False
        await self._store.save(key_id, entity)
        logger.info("API key revoked: %s", key_id)
        return True

    async def delete_key(self, key_id: str) -> bool:
        return await self._store.delete(key_id)

    async def list_keys(self) -> list[dict[str, Any]]:
        all_keys = await self._store.get_all()
        return [
            {
                "id": k.id,
                "name": k.name,
                "created_at": k.created_at,
                "is_active": k.is_active,
                "rate_limit_rpm": k.rate_limit_rpm,
            }
            for k in all_keys.values()
        ]


_service_instance: AuthService | None = None


def get_auth_service() -> AuthService:
    global _service_instance
    if _service_instance is None:
        _service_instance = AuthService()
    return _service_instance
