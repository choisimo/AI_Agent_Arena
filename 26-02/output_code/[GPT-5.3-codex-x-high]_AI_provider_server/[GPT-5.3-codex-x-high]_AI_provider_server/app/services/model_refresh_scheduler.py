from __future__ import annotations

import asyncio
import logging

from app.services.model_catalog_service import ModelCatalogService

logger = logging.getLogger(__name__)


class ModelRefreshScheduler:
    """Background scheduler that periodically refreshes model catalog."""

    def __init__(self, model_catalog_service: ModelCatalogService, interval_seconds: int):
        self._model_catalog_service = model_catalog_service
        self._interval_seconds = interval_seconds
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        if self._interval_seconds <= 0:
            return
        if self._task and not self._task.done():
            return
        self._task = asyncio.create_task(self._run(), name="model-refresh-scheduler")

    async def stop(self) -> None:
        if not self._task:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None

    async def _run(self) -> None:
        while True:
            try:
                await asyncio.sleep(self._interval_seconds)
                await self._model_catalog_service.refresh(force=True)
                logger.debug("Background model catalog refresh completed")
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                logger.exception("Background model catalog refresh failed")
