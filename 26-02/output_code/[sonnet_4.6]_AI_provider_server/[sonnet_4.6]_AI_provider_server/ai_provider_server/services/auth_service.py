"""
Auth Service: API key creation, validation, and management.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import string
from functools import lru_cache

from ..config import get_settings
from ..domain.entities import ApiKey
from ..domain.exceptions import AuthError, NotFoundError
from ..domain.value_objects import RateLimit
from ..repository.factory import create_api_key_repository
from ..repository.interfaces import ApiKeyRepository

_KEY_PREFIX = "aips"
_KEY_LENGTH = 40
_KEY_CHARS = string.ascii_letters + string.digits


def _generate_raw_key() -> str:
    return "".join(secrets.choice(_KEY_CHARS) for _ in range(_KEY_LENGTH))


def _hash_key(raw_key: str, algorithm: str = "sha256") -> str:
    return hashlib.new(algorithm, raw_key.encode()).hexdigest()


def _generate_prefix(raw_key: str) -> str:
    return f"{_KEY_PREFIX}_{raw_key[:8]}"


class AuthService:
    """
    Manages API key lifecycle:
    - create, validate, revoke, list
    - usage tracking
    """

    def __init__(self, repository: ApiKeyRepository) -> None:
        self._repo = repository

    async def create_key(
        self,
        name: str = "Unnamed Key",
        owner_id: str = "default",
        owner_email: str | None = None,
        rate_limit: RateLimit | None = None,
        permissions: dict | None = None,
    ) -> tuple[str, ApiKey]:
        """
        Create a new API key.
        Returns (raw_key, ApiKey entity). The raw_key is shown only once.
        """
        settings = get_settings()
        raw_key = _generate_raw_key()
        prefix = _generate_prefix(raw_key)
        hashed = _hash_key(raw_key, settings.auth.key_hash_algorithm)

        effective_rate_limit = rate_limit or RateLimit(
            requests_per_minute=settings.auth.default_rpm,
            tokens_per_minute=settings.auth.default_tpm,
            requests_per_day=settings.auth.default_rpd,
        )

        key = ApiKey(
            prefix=prefix,
            hashed_key=hashed,
            name=name,
            owner_id=owner_id,
            owner_email=owner_email,
            rate_limit=effective_rate_limit,
            permissions=permissions or {"models": ["*"], "endpoints": ["*"], "actions": ["read", "write"]},
        )

        await self._repo.save(key)
        full_key = f"{prefix}_{raw_key}"
        return full_key, key

    async def validate_key(self, provided_key: str) -> ApiKey:
        """
        Validate an API key. Raises AuthError if invalid/revoked/expired.
        Returns the ApiKey entity on success.
        """
        if not provided_key:
            raise AuthError("API key is required.")

        settings = get_settings()
        raw = provided_key
        if "_" in provided_key:
            parts = provided_key.split("_")
            if len(parts) >= 3:
                raw = parts[-1]

        hashed = _hash_key(raw, settings.auth.key_hash_algorithm)
        key = await self._repo.find_by_hash(hashed)

        if not key:
            hashed_full = _hash_key(provided_key, settings.auth.key_hash_algorithm)
            key = await self._repo.find_by_hash(hashed_full)

        if not key:
            raise AuthError("Invalid API key.")

        if not key.is_active():
            if key.status == "revoked":
                raise AuthError("API key has been revoked.")
            raise AuthError("API key has expired.")

        await self._repo.update_last_used(key.id)
        return key

    async def revoke_key(self, key_id: str) -> None:
        key = await self._repo.find_by_id(key_id)
        if not key:
            raise NotFoundError("API Key", key_id)
        key.status = "revoked"
        await self._repo.save(key)

    async def list_keys(self, owner_id: str | None = None) -> list[ApiKey]:
        return await self._repo.list_all(owner_id)

    async def get_key(self, key_id: str) -> ApiKey:
        key = await self._repo.find_by_id(key_id)
        if not key:
            raise NotFoundError("API Key", key_id)
        return key

    async def record_usage(self, key_id: str, tokens: int = 0) -> None:
        await self._repo.increment_usage(key_id, tokens)


@lru_cache(maxsize=1)
def get_auth_service() -> AuthService:
    return AuthService(create_api_key_repository())
