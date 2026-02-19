from __future__ import annotations

from app.config.settings import Settings
from app.infrastructure.http.integration_http_client import IntegrationHttpClient
from app.infrastructure.http.provider_http_client import ProviderHttpClient
from app.repositories.integration_registry_repository import IntegrationRegistryRepository
from app.repositories.model_catalog_repository import ModelCatalogRepository
from app.repositories.provider_registry_repository import ProviderRegistryRepository
from app.services.agent_skills_service import AgentSkillsService
from app.services.integration_service import IntegrationService
from app.services.mcp_service import MCPService
from app.services.model_catalog_service import ModelCatalogService
from app.services.model_refresh_scheduler import ModelRefreshScheduler
from app.services.openai_gateway_service import OpenAIGatewayService
from app.services.provider_auth_service import ProviderAuthService
from app.services.provider_registry_service import ProviderRegistryService
from app.services.topology_service import TopologyService
from app.services.vector_service import VectorService
from app.services.vector_store_factory import create_vector_store


class AppContainer:
    """Composition root for repositories, services, and infrastructure adapters."""

    def __init__(self, settings: Settings):
        self.settings = settings

        self.provider_registry_repository = ProviderRegistryRepository(settings)
        self.integration_registry_repository = IntegrationRegistryRepository(settings)
        self.model_catalog_repository = ModelCatalogRepository()

        self.provider_http_client = ProviderHttpClient(settings)
        self.integration_http_client = IntegrationHttpClient(settings)

        self.topology_service = TopologyService()
        self.provider_auth_service = ProviderAuthService()

        self.provider_registry_service = ProviderRegistryService(
            registry_repository=self.provider_registry_repository,
            topology_service=self.topology_service,
        )

        self.model_catalog_service = ModelCatalogService(
            settings=settings,
            model_catalog_repository=self.model_catalog_repository,
            provider_registry_service=self.provider_registry_service,
            provider_http_client=self.provider_http_client,
            provider_auth_service=self.provider_auth_service,
        )

        self.openai_gateway_service = OpenAIGatewayService(
            model_catalog_service=self.model_catalog_service,
            provider_registry_service=self.provider_registry_service,
            provider_auth_service=self.provider_auth_service,
            provider_http_client=self.provider_http_client,
        )

        self.integration_service = IntegrationService(
            registry_repository=self.integration_registry_repository,
            integration_http_client=self.integration_http_client,
        )

        self.vector_store = create_vector_store(settings)
        self.vector_service = VectorService(self.vector_store)

        self.agent_skills_service = AgentSkillsService(
            settings=settings,
            provider_registry_service=self.provider_registry_service,
            model_catalog_service=self.model_catalog_service,
            integration_service=self.integration_service,
        )

        self.mcp_service = MCPService(
            model_catalog_service=self.model_catalog_service,
            provider_registry_service=self.provider_registry_service,
            openai_gateway_service=self.openai_gateway_service,
            agent_skills_service=self.agent_skills_service,
        )

        self.model_refresh_scheduler = ModelRefreshScheduler(
            model_catalog_service=self.model_catalog_service,
            interval_seconds=settings.model_refresh_interval_seconds,
        )

    async def startup(self) -> None:
        if self.settings.startup_model_refresh:
            await self.model_catalog_service.refresh(force=True)
        else:
            await self.model_catalog_service.refresh(force=False)
        self.model_refresh_scheduler.start()

    async def shutdown(self) -> None:
        await self.model_refresh_scheduler.stop()
        await self.provider_http_client.close()
        await self.integration_service.close()
        await self.vector_service.close()
