from __future__ import annotations

from app.domain.errors import RegistryError, TopologyConflictError
from app.domain.models import (
    ProviderConnectionConfig,
    ProviderRegistry,
    TopologyValidationReport,
)
from app.repositories.provider_registry_repository import ProviderRegistryRepository
from app.services.topology_service import TopologyService


class ProviderRegistryService:
    """Application service for provider registry and topology validation."""

    def __init__(
        self,
        registry_repository: ProviderRegistryRepository,
        topology_service: TopologyService,
    ):
        self._registry_repository = registry_repository
        self._topology_service = topology_service
        self._latest_report: TopologyValidationReport | None = None

    def get_registry(self, force_reload: bool = False) -> ProviderRegistry:
        registry = self._registry_repository.load(force_reload=force_reload)
        report = self._topology_service.validate(registry)
        self._latest_report = report

        if not report.valid:
            raise TopologyConflictError(self._format_report(report))

        return registry

    def get_topology_report(self, force_reload: bool = False) -> TopologyValidationReport:
        registry = self._registry_repository.load(force_reload=force_reload)
        report = self._topology_service.validate(registry)
        self._latest_report = report
        return report

    def list_enabled_providers(self, force_reload: bool = False) -> list[ProviderConnectionConfig]:
        registry = self.get_registry(force_reload=force_reload)
        return [provider for provider in registry.providers if provider.enabled]

    def ordered_enabled_providers(
        self,
        force_reload: bool = False,
        registry: ProviderRegistry | None = None,
    ) -> list[ProviderConnectionConfig]:
        if registry is None:
            registry = self.get_registry(force_reload=force_reload)

        provider_map = {
            provider.id: provider for provider in registry.providers if provider.enabled
        }
        ordered_ids = self._topology_service.ordered_provider_ids(registry)
        return [provider_map[provider_id] for provider_id in ordered_ids if provider_id in provider_map]

    def get_provider(self, provider_id: str) -> ProviderConnectionConfig:
        provider = self.get_provider_or_none(provider_id)
        if provider is None:
            raise RegistryError(f"Enabled provider not found: {provider_id}")
        return provider

    def get_provider_or_none(self, provider_id: str) -> ProviderConnectionConfig | None:
        if not provider_id:
            return None

        registry = self.get_registry()
        for provider in registry.providers:
            if provider.id == provider_id and provider.enabled:
                return provider
        return None

    @property
    def latest_report(self) -> TopologyValidationReport | None:
        return self._latest_report

    @staticmethod
    def _format_report(report: TopologyValidationReport) -> str:
        if not report.issues:
            return "Provider topology validation failed"
        messages = [f"[{issue.severity}] {issue.provider_id}: {issue.message}" for issue in report.issues]
        return "Provider topology validation failed: " + "; ".join(messages)
