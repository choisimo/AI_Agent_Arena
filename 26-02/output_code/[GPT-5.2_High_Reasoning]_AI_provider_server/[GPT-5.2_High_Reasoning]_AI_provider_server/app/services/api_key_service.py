from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.domain.api_key import ApiKeyOwner, ApiKeyRecord
from app.repositories.api_key_repository import ApiKeyRepository
from app.utils.crypto import GeneratedApiKey, generate_api_key, hash_api_key
from app.utils.errors import AuthError, NotFoundError


@dataclass(frozen=True)
class CreatedApiKey:
    id: str
    key: str
    prefix: str
    name: str
    created_at: datetime


class ApiKeyService:
    def __init__(self, repo: ApiKeyRepository):
        self._repo = repo

    def create_key(self, name: str, owner_id: str, owner_email: str | None = None) -> CreatedApiKey:
        gen: GeneratedApiKey = generate_api_key()
        key_id = f"key_{datetime.utcnow().timestamp():.0f}_{gen.prefix}"

        record = ApiKeyRecord(
            id=key_id,
            prefix=gen.prefix,
            hashed_key=gen.hashed_key,
            name=name,
            owner=ApiKeyOwner(id=owner_id, email=owner_email),
        )
        self._repo.upsert(record)

        return CreatedApiKey(
            id=record.id,
            key=gen.key,
            prefix=record.prefix,
            name=record.name,
            created_at=record.created_at,
        )

    def validate_key(self, provided: str) -> ApiKeyRecord:
        if not provided:
            raise AuthError("API key is required")

        hashed = hash_api_key(provided)
        record = self._repo.find_by_hash(hashed)
        if record is None:
            raise AuthError("Invalid API key")

        if record.status != "active":
            raise AuthError("API key is revoked")

        if record.expires_at and record.expires_at < datetime.utcnow():
            raise AuthError("API key is expired")

        record.last_used_at = datetime.utcnow()
        self._repo.upsert(record)
        return record

    def list_keys(self) -> list[ApiKeyRecord]:
        return self._repo.list()

    def revoke_key(self, key_id: str) -> None:
        record = self._repo.get(key_id)
        if record is None:
            raise NotFoundError(f"API key not found: {key_id}")
        record.status = "revoked"
        self._repo.upsert(record)
