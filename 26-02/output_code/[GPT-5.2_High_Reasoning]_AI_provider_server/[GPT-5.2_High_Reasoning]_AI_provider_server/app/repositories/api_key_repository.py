from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any

from app.domain.api_key import ApiKeyRecord
from app.utils.errors import ConfigError


class ApiKeyRepository:
    def __init__(self, path: str):
        self._path = path

    def _ensure_parent_dir(self) -> None:
        parent = os.path.dirname(os.path.abspath(self._path))
        if parent:
            os.makedirs(parent, exist_ok=True)

    def _load(self) -> list[dict[str, Any]]:
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return []
        except Exception as e:
            raise ConfigError(f"Failed to read api keys store: {e}")

        if not isinstance(data, list):
            raise ConfigError("Invalid api keys store (expected list)")
        return data

    def _save(self, items: list[dict[str, Any]]) -> None:
        self._ensure_parent_dir()
        tmp = self._path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, default=_json_default, indent=2)
        os.replace(tmp, self._path)

    def list(self) -> list[ApiKeyRecord]:
        return [ApiKeyRecord.model_validate(x) for x in self._load()]

    def get(self, key_id: str) -> ApiKeyRecord | None:
        items = self.list()
        return next((k for k in items if k.id == key_id), None)

    def find_by_hash(self, hashed: str) -> ApiKeyRecord | None:
        items = self.list()
        return next((k for k in items if k.hashed_key == hashed), None)

    def upsert(self, record: ApiKeyRecord) -> None:
        items = self._load()
        out: list[dict[str, Any]] = []
        found = False
        for x in items:
            if isinstance(x, dict) and x.get("id") == record.id:
                out.append(record.model_dump())
                found = True
            else:
                out.append(x)
        if not found:
            out.append(record.model_dump())
        self._save(out)


def _json_default(obj: Any):
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Type not serializable: {type(obj)}")
