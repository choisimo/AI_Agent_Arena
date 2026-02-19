from __future__ import annotations

from app.domain.errors import RegistryError
from app.domain.integration_models import IntegrationTarget
from app.dto.integration_dto import IntegrationRelayRequest
from app.infrastructure.http.integration_http_client import IntegrationHttpClient
from app.repositories.integration_registry_repository import IntegrationRegistryRepository


class IntegrationService:
    """Service for external server integration relay operations."""

    def __init__(
        self,
        registry_repository: IntegrationRegistryRepository,
        integration_http_client: IntegrationHttpClient,
    ):
        self._registry_repository = registry_repository
        self._integration_http_client = integration_http_client

    def list_targets(self, force_reload: bool = False) -> list[IntegrationTarget]:
        targets = self._registry_repository.load(force_reload=force_reload)
        return sorted(targets.values(), key=lambda target: target.id)

    def get_target(self, target_id: str) -> IntegrationTarget:
        targets = self._registry_repository.load(force_reload=False)
        target = targets.get(target_id)
        if target is None:
            raise RegistryError(f"Integration target not found: {target_id}")
        return target

    async def relay(self, target_id: str, request: IntegrationRelayRequest) -> dict:
        target = self.get_target(target_id)
        return await self._integration_http_client.relay(
            target=target,
            method=request.method,
            path=request.path,
            query=request.query,
            headers=request.headers,
            body=request.body,
        )

    async def close(self) -> None:
        await self._integration_http_client.close()
