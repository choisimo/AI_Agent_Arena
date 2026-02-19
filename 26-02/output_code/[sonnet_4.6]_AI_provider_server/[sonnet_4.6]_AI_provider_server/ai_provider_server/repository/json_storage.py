"""JSON file-based API key repository implementation."""
from __future__ import annotations

import json
import os
from pathlib import Path

import aiofiles
import aiofiles.os

from ..domain.entities import ApiKey
from ..domain.enums import StorageType
from .interfaces import ApiKeyRepository

_STORAGE_VERSION = 1
_FILENAME = "api-keys.json"


class JsonApiKeyRepository(ApiKeyRepository):
    """Persists API keys as a JSON file with atomic writes."""

    def __init__(self, storage_path: str) -> None:
        self._dir = Path(storage_path)
        self._file = self._dir / _FILENAME
        self._initialized = False

    async def _ensure_initialized(self) -> None:
        if self._initialized:
            return
        await aiofiles.os.makedirs(str(self._dir), exist_ok=True)
        if not self._file.exists():
            await self._write({"version": _STORAGE_VERSION, "keys": {}})
        self._initialized = True

    async def _read(self) -> dict:
        try:
            async with aiofiles.open(str(self._file), "r", encoding="utf-8") as f:
                return json.loads(await f.read())
        except FileNotFoundError:
            return {"version": _STORAGE_VERSION, "keys": {}}

    async def _write(self, data: dict) -> None:
        tmp = str(self._file) + ".tmp"
        async with aiofiles.open(tmp, "w", encoding="utf-8") as f:
            await f.write(json.dumps(data, indent=2, ensure_ascii=False))
        os.replace(tmp, str(self._file))

    async def save(self, key: ApiKey) -> ApiKey:
        await self._ensure_initialized()
        data = await self._read()
        data["keys"][key.id] = key.to_dict()
        await self._write(data)
        return key

    async def find_by_id(self, key_id: str) -> ApiKey | None:
        await self._ensure_initialized()
        data = await self._read()
        raw = data["keys"].get(key_id)
        return ApiKey.from_dict(raw) if raw else None

    async def find_by_hash(self, hashed_key: str) -> ApiKey | None:
        await self._ensure_initialized()
        data = await self._read()
        for raw in data["keys"].values():
            if raw.get("hashed_key") == hashed_key:
                return ApiKey.from_dict(raw)
        return None

    async def list_all(self, owner_id: str | None = None) -> list[ApiKey]:
        await self._ensure_initialized()
        data = await self._read()
        keys = [ApiKey.from_dict(v) for v in data["keys"].values()]
        if owner_id:
            keys = [k for k in keys if k.owner_id == owner_id]
        return keys

    async def delete(self, key_id: str) -> bool:
        await self._ensure_initialized()
        data = await self._read()
        if key_id not in data["keys"]:
            return False
        del data["keys"][key_id]
        await self._write(data)
        return True

    async def update_last_used(self, key_id: str) -> None:
        await self._ensure_initialized()
        data = await self._read()
        if key_id in data["keys"]:
            from datetime import datetime, timezone
            data["keys"][key_id]["last_used_at"] = datetime.now(timezone.utc).isoformat()
            await self._write(data)

    async def increment_usage(self, key_id: str, tokens: int = 0) -> None:
        await self._ensure_initialized()
        data = await self._read()
        if key_id in data["keys"]:
            entry = data["keys"][key_id]
            entry["total_requests"] = entry.get("total_requests", 0) + 1
            entry["total_tokens"] = entry.get("total_tokens", 0) + tokens
            from datetime import datetime, timezone
            entry["last_used_at"] = datetime.now(timezone.utc).isoformat()
            await self._write(data)
