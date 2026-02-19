from __future__ import annotations

import os
import re
from typing import Any

from app.repositories.yaml_file_repository import ReloadingYamlFileRepository
from app.utils.errors import ConfigError


_ENV_REF_RE = re.compile(r"^\$\{ENV:([A-Za-z_][A-Za-z0-9_]*)\}$")


class SecretsRepository:
    def __init__(self, path: str):
        self._repo = ReloadingYamlFileRepository(path)

    def get_secret(self, key: str) -> str | None:
        data = self._repo.load()
        secrets = data.get("secrets", {})
        if not isinstance(secrets, dict):
            raise ConfigError("Invalid secrets.yaml: secrets must be a mapping")

        raw = secrets.get(key)
        if raw is None:
            return None

        if isinstance(raw, str):
            m = _ENV_REF_RE.match(raw.strip())
            if m:
                return os.environ.get(m.group(1))
            return raw

        raise ConfigError(f"Invalid secret value for '{key}' (expected string)")

    def list_keys(self) -> list[str]:
        data = self._repo.load()
        secrets = data.get("secrets", {})
        if not isinstance(secrets, dict):
            return []
        return list(secrets.keys())
