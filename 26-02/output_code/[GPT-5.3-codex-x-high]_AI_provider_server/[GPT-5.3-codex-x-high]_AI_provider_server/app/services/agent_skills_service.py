from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.config.settings import Settings
from app.domain.errors import RegistryError
from app.dto.skills_dto import SkillInfo
from app.services.integration_service import IntegrationService
from app.services.model_catalog_service import ModelCatalogService
from app.services.provider_registry_service import ProviderRegistryService

SkillHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class AgentSkillsService:
    """Service for skill discovery and invocation."""

    def __init__(
        self,
        settings: Settings,
        provider_registry_service: ProviderRegistryService,
        model_catalog_service: ModelCatalogService,
        integration_service: IntegrationService,
    ):
        self._settings = settings
        self._provider_registry_service = provider_registry_service
        self._model_catalog_service = model_catalog_service
        self._integration_service = integration_service
        self._skills: dict[str, tuple[str, SkillHandler]] = {
            "provider_topology_summary": (
                "Summarize provider topology and conflict report",
                self._provider_topology_summary,
            ),
            "model_catalog_summary": (
                "Summarize active/deprecated model catalog state",
                self._model_catalog_summary,
            ),
            "integration_targets": (
                "List configured external integration targets",
                self._integration_targets,
            ),
        }

    def list_skills(self) -> list[SkillInfo]:
        return [
            SkillInfo(name=name, description=description)
            for name, (description, _) in sorted(self._skills.items(), key=lambda item: item[0])
        ]

    async def invoke(self, name: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self._settings.agent_skills_enabled:
            raise RegistryError("Agent skills are disabled")

        entry = self._skills.get(name)
        if entry is None:
            raise RegistryError(f"Unknown skill: {name}")

        _, handler = entry
        return await handler(payload or {})

    async def _provider_topology_summary(self, payload: dict[str, Any]) -> dict[str, Any]:
        force_reload = bool(payload.get("force_reload", False))
        report = self._provider_registry_service.get_topology_report(force_reload=force_reload)
        providers = self._provider_registry_service.list_enabled_providers(force_reload=force_reload)
        return {
            "valid": report.valid,
            "provider_count": len(providers),
            "issues": [issue.model_dump() for issue in report.issues],
        }

    async def _model_catalog_summary(self, payload: dict[str, Any]) -> dict[str, Any]:
        force_refresh = bool(payload.get("force_refresh", False))
        if force_refresh:
            await self._model_catalog_service.refresh(force=True)
        return await self._model_catalog_service.stats()

    async def _integration_targets(self, payload: dict[str, Any]) -> dict[str, Any]:
        force_reload = bool(payload.get("force_reload", False))
        targets = self._integration_service.list_targets(force_reload=force_reload)
        return {
            "targets": [target.model_dump() for target in targets],
            "count": len(targets),
        }
