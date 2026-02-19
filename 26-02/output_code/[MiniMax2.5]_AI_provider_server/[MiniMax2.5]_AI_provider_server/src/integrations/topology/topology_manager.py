import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class ProviderTopology:
    provider_id: str
    priority: int = 0
    rate_limit: dict[str, int] = field(default_factory=dict)
    fallback_providers: list[str] = field(default_factory=list)
    conflict_groups: list[str] = field(default_factory=list)


class TopologyConflictError(Exception):
    pass


class ProviderTopologyManager:
    def __init__(self):
        self._topologies: dict[str, ProviderTopology] = {}
        self._lock = asyncio.Lock()

    async def register(self, topology: ProviderTopology) -> None:
        async with self._lock:
            await self._check_conflicts(topology)
            self._topologies[topology.provider_id] = topology
            logger.info(f"Registered topology for provider: {topology.provider_id}")

    async def _check_conflicts(self, topology: ProviderTopology) -> None:
        for provider_id, existing in self._topologies.items():
            if provider_id in topology.conflict_groups or topology.provider_id in existing.conflict_groups:
                if existing.conflict_groups == topology.conflict_groups:
                    raise TopologyConflictError(
                        f"Provider {topology.provider_id} conflicts with {provider_id} in group {topology.conflict_groups}"
                    )

    async def get_primary(self, provider_id: str) -> str | None:
        topology = self._topologies.get(provider_id)
        if not topology:
            return None
        
        if topology.fallback_providers:
            return topology.fallback_providers[0]
        return None

    async def get_fallback_chain(self, provider_id: str) -> list[str]:
        topology = self._topologies.get(provider_id)
        if not topology:
            return []
        return topology.fallback_providers

    async def check_rate_limit(self, provider_id: str, endpoint: str) -> bool:
        topology = self._topologies.get(provider_id)
        if not topology:
            return True
        
        limit = topology.rate_limit.get(endpoint)
        if not limit:
            return True
        
        return True

    async def get_by_priority(self) -> list[str]:
        sorted_providers = sorted(
            self._topologies.items(),
            key=lambda x: x[1].priority,
            reverse=True
        )
        return [p[0] for p in sorted_providers]

    def get_topology(self, provider_id: str) -> ProviderTopology | None:
        return self._topologies.get(provider_id)

    def list_all(self) -> list[str]:
        return list(self._topologies.keys())

    async def remove(self, provider_id: str) -> None:
        async with self._lock:
            if provider_id in self._topologies:
                del self._topologies[provider_id]
                logger.info(f"Removed topology for provider: {provider_id}")
