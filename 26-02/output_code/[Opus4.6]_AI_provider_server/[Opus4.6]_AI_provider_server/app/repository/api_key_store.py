from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.domain.models import ApiKeyEntity
from app.repository.base import BaseRepository
from app.util.crypto import hash_key

logger = logging.getLogger(__name__)


class ApiKeyStore(BaseRepository[ApiKeyEntity]):
    """File-based API key store with hashed key lookup."""

    def __init__(self) -> None:
        self._keys: dict[str, ApiKeyEntity] = {}
        self._hash_to_id: dict[str, str] = {}

    async def load(self) -> None:
        settings = get_settings()
        storage_path = Path(settings.storage.path) / "api_keys.json"
        if storage_path.exists():
            try:
                data = json.loads(storage_path.read_text(encoding="utf-8"))
                for item in data:
                    entity = ApiKeyEntity(
                        id=item["id"],
                        key_hash=item["key_hash"],
                        name=item.get("name", ""),
                        created_at=item.get("created_at", 0),
                        rate_limit_rpm=item.get("rate_limit_rpm", 60),
                        rate_limit_tpm=item.get("rate_limit_tpm", 100000),
                        rate_limit_rpd=item.get("rate_limit_rpd", 10000),
                        is_active=item.get("is_active", True),
                    )
                    self._keys[entity.id] = entity
                    self._hash_to_id[entity.key_hash] = entity.id
                logger.info("Loaded %d API keys from storage", len(self._keys))
            except Exception as e:
                logger.error("Failed to load API keys: %s", e)

    async def _persist(self) -> None:
        settings = get_settings()
        storage_dir = Path(settings.storage.path)
        storage_dir.mkdir(parents=True, exist_ok=True)
        storage_path = storage_dir / "api_keys.json"
        data = [
            {
                "id": k.id,
                "key_hash": k.key_hash,
                "name": k.name,
                "created_at": k.created_at,
                "rate_limit_rpm": k.rate_limit_rpm,
                "rate_limit_tpm": k.rate_limit_tpm,
                "rate_limit_rpd": k.rate_limit_rpd,
                "is_active": k.is_active,
            }
            for k in self._keys.values()
        ]
        storage_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    async def get(self, id: str) -> ApiKeyEntity | None:
        return self._keys.get(id)

    async def get_by_hash(self, key_hash: str) -> ApiKeyEntity | None:
        key_id = self._hash_to_id.get(key_hash)
        if key_id:
            return self._keys.get(key_id)
        return None

    async def get_all(self) -> dict[str, ApiKeyEntity]:
        return dict(self._keys)

    async def save(self, id: str, entity: ApiKeyEntity) -> None:
        self._keys[id] = entity
        self._hash_to_id[entity.key_hash] = id
        await self._persist()

    async def delete(self, id: str) -> bool:
        entity = self._keys.pop(id, None)
        if entity:
            self._hash_to_id.pop(entity.key_hash, None)
            await self._persist()
            return True
        return False

    async def close(self) -> None:
        self._keys.clear()
        self._hash_to_id.clear()


_store_instance: ApiKeyStore | None = None


def get_api_key_store() -> ApiKeyStore:
    global _store_instance
    if _store_instance is None:
        _store_instance = ApiKeyStore()
    return _store_instance
