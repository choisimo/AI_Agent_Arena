from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any

import yaml

from app.utils.errors import ConfigError


_ENV_REF_RE = re.compile(r"^\$\{ENV:([A-Za-z_][A-Za-z0-9_]*)\}$")


@dataclass
class YamlFileSnapshot:
    path: str
    mtime: float
    data: dict[str, Any]


class ReloadingYamlFileRepository:
    def __init__(self, path: str):
        self._path = path
        self._snapshot: YamlFileSnapshot | None = None

    def load(self) -> dict[str, Any]:
        try:
            mtime = os.path.getmtime(self._path)
        except FileNotFoundError:
            raise ConfigError(f"Config file not found: {self._path}")

        if self._snapshot and self._snapshot.mtime == mtime:
            return self._snapshot.data

        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except Exception as e:
            raise ConfigError(f"Failed to load YAML config {self._path}: {e}")

        if not isinstance(data, dict):
            raise ConfigError(f"Invalid YAML root object in {self._path} (expected mapping)")

        data = _expand_env_refs(data)

        self._snapshot = YamlFileSnapshot(path=self._path, mtime=mtime, data=data)
        return data


def _expand_env_refs(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _expand_env_refs(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand_env_refs(v) for v in value]
    if isinstance(value, str):
        m = _ENV_REF_RE.match(value.strip())
        if not m:
            return value
        env_key = m.group(1)
        env_val = os.environ.get(env_key)
        if env_val is None:
            return value
        return env_val
    return value
