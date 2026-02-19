from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config.settings import Settings
from app.domain.errors import RegistryError
from app.domain.models import ProviderRegistry


class ProviderRegistryRepository:
    """Loads provider registry from settings-driven sources."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._cached_registry: ProviderRegistry | None = None

    def load(self, force_reload: bool = False) -> ProviderRegistry:
        if self._cached_registry is not None and not force_reload:
            return self._cached_registry

        payload = self._resolve_payload()
        try:
            registry = ProviderRegistry.model_validate(payload)
        except Exception as exc:  # noqa: BLE001
            raise RegistryError(f"Invalid provider registry payload: {exc}") from exc

        self._cached_registry = registry
        return registry

    def _resolve_payload(self) -> dict[str, Any]:
        inline_payload = self._settings.provider_registry_payload()
        if inline_payload is not None:
            return inline_payload

        path = self._settings.provider_registry_path
        if path:
            return self._read_json_file(path)

        raise RegistryError(
            "Provider registry is not configured. "
            "Set AI_PROVIDER_PROVIDER_REGISTRY_PATH or AI_PROVIDER_PROVIDER_REGISTRY_JSON."
        )

    @staticmethod
    def _read_json_file(path_value: str) -> dict[str, Any]:
        path = Path(path_value).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path

        if not path.exists():
            raise RegistryError(f"Provider registry file not found: {path}")

        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise RegistryError(f"Provider registry file is not valid JSON: {path}") from exc

        if not isinstance(payload, dict):
            raise RegistryError("Provider registry file must contain a JSON object")

        return payload
