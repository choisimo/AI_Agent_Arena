from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)


class HttpClientManager:
    """Manages shared httpx.AsyncClient instances per provider to prevent resource leaks."""

    def __init__(self) -> None:
        self._clients: dict[str, httpx.AsyncClient] = {}

    def get_client(
        self,
        name: str,
        timeout: float = 120.0,
        connect_timeout: float = 30.0,
        **kwargs: object,
    ) -> httpx.AsyncClient:
        if name not in self._clients:
            self._clients[name] = httpx.AsyncClient(
                timeout=httpx.Timeout(timeout, connect=connect_timeout),
                follow_redirects=True,
                **kwargs,  # type: ignore[arg-type]
            )
            logger.debug("Created HTTP client: %s", name)
        return self._clients[name]

    async def close_client(self, name: str) -> None:
        client = self._clients.pop(name, None)
        if client:
            await client.aclose()
            logger.debug("Closed HTTP client: %s", name)

    async def close_all(self) -> None:
        for name in list(self._clients.keys()):
            await self.close_client(name)


_manager_instance: HttpClientManager | None = None


def get_http_client_manager() -> HttpClientManager:
    global _manager_instance
    if _manager_instance is None:
        _manager_instance = HttpClientManager()
    return _manager_instance
