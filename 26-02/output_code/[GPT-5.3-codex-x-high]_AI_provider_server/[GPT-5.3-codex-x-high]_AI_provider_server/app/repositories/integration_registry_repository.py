from __future__ import annotations

import json
from pathlib import Path

from app.config.settings import Settings
from app.domain.integration_models import IntegrationTarget


class IntegrationRegistryRepository:
    """Loads optional integration target registry for external relay endpoints."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._cache: dict[str, IntegrationTarget] | None = None

    def load(self, force_reload: bool = False) -> dict[str, IntegrationTarget]:
        if self._cache is not None and not force_reload:
            return self._cache

        payload = self._resolve_payload()
        targets = self._parse_payload(payload)
        self._cache = targets
        return targets

    def _resolve_payload(self) -> dict[str, object]:
        inline_payload = self._settings.integration_targets_payload()
        if inline_payload is not None:
            return inline_payload

        path_value = self._settings.integration_targets_path
        if not path_value:
            return {"targets": []}

        path = Path(path_value).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path

        if not path.exists():
            return {"targets": []}

        try:
            parsed = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {"targets": []}

        if not isinstance(parsed, dict):
            return {"targets": []}

        return parsed

    @staticmethod
    def _parse_payload(payload: dict[str, object]) -> dict[str, IntegrationTarget]:
        raw_targets = payload.get("targets", [])
        if not isinstance(raw_targets, list):
            return {}

        parsed_targets: dict[str, IntegrationTarget] = {}
        for item in raw_targets:
            if not isinstance(item, dict):
                continue
            try:
                target = IntegrationTarget.model_validate(item)
            except Exception:  # noqa: BLE001
                continue
            parsed_targets[target.id] = target

        return parsed_targets
