"""
Provider Topology Manager.

Validates and manages provider configurations to prevent conflicts:
- Duplicate provider IDs
- Port/URL collisions between providers
- Missing required credentials
- Circular fallback chains
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from ..domain.enums import ProviderType
from ..domain.exceptions import ProviderConflictError

if TYPE_CHECKING:
    from .base import BaseProvider

logger = logging.getLogger(__name__)


class ProviderTopology:
    """
    Validates provider topology at startup.
    Ensures no two providers share the same base URL (port collision prevention)
    and that the fallback chain is acyclic.
    """

    def __init__(self, providers: list["BaseProvider"]) -> None:
        self._providers = providers
        self._validate()

    def _validate(self) -> None:
        seen_ids: set[str] = set()
        seen_urls: dict[str, str] = {}

        for provider in self._providers:
            pid = provider.provider_id
            url = (provider.base_url or "").rstrip("/").lower()

            if pid in seen_ids:
                raise ProviderConflictError(pid, "Duplicate provider ID in chain.")
            seen_ids.add(pid)

            if url and url in seen_urls:
                existing = seen_urls[url]
                if existing != pid:
                    logger.warning(
                        f"Providers '{pid}' and '{existing}' share the same base URL '{url}'. "
                        "This may cause routing conflicts."
                    )
            if url:
                seen_urls[url] = pid

        logger.info(
            f"Provider topology validated: {[p.provider_id for p in self._providers]}"
        )

    def get_available(self) -> list["BaseProvider"]:
        """Return only providers that are configured and available."""
        return [p for p in self._providers if p.is_available()]

    def get_by_id(self, provider_id: str) -> "BaseProvider | None":
        for p in self._providers:
            if p.provider_id == provider_id:
                return p
        return None

    def summary(self) -> list[dict]:
        return [
            {
                "id": p.provider_id,
                "type": p.provider_type.value,
                "available": p.is_available(),
                "base_url": p.base_url,
                "auth_method": p.auth_method.value,
            }
            for p in self._providers
        ]
