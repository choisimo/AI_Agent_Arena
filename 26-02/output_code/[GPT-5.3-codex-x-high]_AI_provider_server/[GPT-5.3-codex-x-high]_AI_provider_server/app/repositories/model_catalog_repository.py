from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from app.domain.models import ModelCatalogSnapshot


class ModelCatalogRepository:
    """In-memory repository for model catalog snapshots."""

    def __init__(self):
        self._snapshot = ModelCatalogSnapshot(
            refreshed_at=datetime.fromtimestamp(0, tz=UTC),
            models={},
            source_errors={},
        )
        self._lock = asyncio.Lock()

    async def get_snapshot(self) -> ModelCatalogSnapshot:
        async with self._lock:
            return self._snapshot

    async def update_snapshot(self, snapshot: ModelCatalogSnapshot) -> ModelCatalogSnapshot:
        async with self._lock:
            self._snapshot = snapshot
            return snapshot
