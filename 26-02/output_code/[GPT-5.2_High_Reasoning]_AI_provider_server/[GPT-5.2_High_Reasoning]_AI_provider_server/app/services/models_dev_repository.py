from __future__ import annotations

import asyncio
import time
from typing import Any

from app.config.settings import get_settings
from app.services.http_client_service import HttpClientService
from app.utils.errors import UpstreamError


class ModelsDevRepository:
    def __init__(self, http_client: HttpClientService):
        self._http_client = http_client
        self._lock = asyncio.Lock()
        self._last_fetch: float = 0
        self._cache: dict[str, Any] | None = None

    async def get(self, force: bool = False) -> dict[str, Any]:
        settings = get_settings()
        now = time.time()

        if not force and self._cache is not None and (now - self._last_fetch) < settings.models_cache_ttl_seconds:
            return self._cache

        async with self._lock:
            now = time.time()
            if (
                not force
                and self._cache is not None
                and (now - self._last_fetch) < settings.models_cache_ttl_seconds
            ):
                return self._cache

            client = await self._http_client.get_client()
            try:
                resp = await client.get(settings.models_dev_url)
                resp.raise_for_status()
                data = resp.json()
                if not isinstance(data, dict):
                    raise UpstreamError("models.dev returned invalid JSON", status_code=502)
                self._cache = data
                self._last_fetch = now
                return data
            except Exception as e:
                if self._cache is not None:
                    return self._cache
                raise UpstreamError("Failed to fetch models", status_code=502, detail=str(e))
