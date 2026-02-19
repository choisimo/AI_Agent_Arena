from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any

from app.providers.auth_strategies import DeviceCodeToken
from app.utils.errors import ConfigError


@dataclass
class TokenRecord:
    provider_id: str
    token: DeviceCodeToken


class TokenRepository:
    def __init__(self, path: str):
        self._path = path

    def _ensure_parent_dir(self) -> None:
        parent = os.path.dirname(os.path.abspath(self._path))
        if parent:
            os.makedirs(parent, exist_ok=True)

    def _load(self) -> dict[str, Any]:
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return {}
        except Exception as e:
            raise ConfigError(f"Failed to read token store: {e}")

        if not isinstance(data, dict):
            raise ConfigError("Invalid token store (expected object)")
        return data

    def _save(self, data: dict[str, Any]) -> None:
        self._ensure_parent_dir()
        tmp = self._path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self._path)

    def get(self, provider_id: str) -> DeviceCodeToken | None:
        data = self._load()
        raw = data.get(provider_id)
        if not isinstance(raw, dict):
            return None
        try:
            token = DeviceCodeToken(
                access_token=str(raw.get("access_token", "")),
                token_type=str(raw.get("token_type", "Bearer")),
                expires_at=raw.get("expires_at"),
            )
        except Exception:
            return None

        if not token.access_token:
            return None
        if token.is_expired():
            return None
        return token

    def put(self, provider_id: str, token: DeviceCodeToken) -> None:
        data = self._load()
        data[provider_id] = {
            "access_token": token.access_token,
            "token_type": token.token_type,
            "expires_at": token.expires_at,
            "stored_at": time.time(),
        }
        self._save(data)

    def delete(self, provider_id: str) -> None:
        data = self._load()
        if provider_id in data:
            del data[provider_id]
            self._save(data)
