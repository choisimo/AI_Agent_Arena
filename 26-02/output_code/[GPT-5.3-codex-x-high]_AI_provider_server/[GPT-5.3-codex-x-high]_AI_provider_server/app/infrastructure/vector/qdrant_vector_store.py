from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Any

import httpx

from app.config.settings import Settings
from app.domain.errors import VectorBackendError
from app.domain.vector_models import VectorRecord, VectorSearchHit


class QdrantVectorStore:
    """Qdrant vector store backend via REST API."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._client: httpx.AsyncClient | None = None
        self._collection_ready = False

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        self._collection_ready = False

    async def upsert(self, documents: Sequence[VectorRecord]) -> int:
        if not documents:
            return 0
        await self._ensure_collection()

        points = []
        for document in documents:
            self._validate_dimension(document.vector)
            payload = dict(document.metadata)
            if document.text is not None:
                payload["text"] = document.text
            points.append(
                {
                    "id": document.id,
                    "vector": list(document.vector),
                    "payload": payload,
                }
            )

        response = await self._request(
            method="PUT",
            path=f"/collections/{self._settings.vector_collection_name}/points",
            json={"points": points},
            params={"wait": "true"},
        )

        status = response.get("status")
        if status not in {"ok", None}:
            raise VectorBackendError(f"Unexpected Qdrant upsert status: {status}")

        return len(points)

    async def search(
        self,
        vector: Sequence[float],
        top_k: int,
        min_score: float | None = None,
    ) -> list[VectorSearchHit]:
        await self._ensure_collection()
        self._validate_dimension(vector)

        response = await self._request(
            method="POST",
            path=f"/collections/{self._settings.vector_collection_name}/points/search",
            json={
                "vector": list(vector),
                "limit": top_k,
                "with_payload": True,
            },
        )

        raw_results = response.get("result", [])
        if not isinstance(raw_results, list):
            return []

        hits: list[VectorSearchHit] = []
        for item in raw_results:
            if not isinstance(item, dict):
                continue
            score = float(item.get("score", 0.0))
            if min_score is not None and score < min_score:
                continue
            payload = item.get("payload", {}) if isinstance(item.get("payload"), dict) else {}
            text = payload.get("text") if isinstance(payload.get("text"), str) else None
            metadata = {
                str(k): v
                for k, v in payload.items()
                if k != "text" and isinstance(v, (str, int, float, bool))
            }
            hits.append(
                VectorSearchHit(
                    id=str(item.get("id")),
                    score=score,
                    text=text,
                    metadata=metadata,
                )
            )

        return hits

    async def _ensure_collection(self) -> None:
        if self._collection_ready:
            return

        await self._request(
            method="PUT",
            path=f"/collections/{self._settings.vector_collection_name}",
            json={
                "vectors": {
                    "size": self._settings.vector_dimension,
                    "distance": "Cosine",
                }
            },
        )
        self._collection_ready = True

    async def _request(
        self,
        *,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        client = await self._get_client()
        url = f"{self._base_url()}{path}"

        try:
            response = await client.request(
                method=method,
                url=url,
                json=json,
                params=params,
                headers=self._headers(),
            )
        except httpx.HTTPError as exc:
            raise VectorBackendError(f"Qdrant request failed: {exc}") from exc

        if response.status_code >= 400:
            raise VectorBackendError(
                f"Qdrant request failed with status {response.status_code}: {response.text}"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise VectorBackendError("Qdrant response is not valid JSON") from exc

        if not isinstance(payload, dict):
            raise VectorBackendError("Qdrant response must be a JSON object")

        return payload

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            timeout = httpx.Timeout(
                self._settings.request_timeout_seconds,
                connect=self._settings.connect_timeout_seconds,
            )
            self._client = httpx.AsyncClient(timeout=timeout)
        return self._client

    def _base_url(self) -> str:
        if not self._settings.qdrant_url:
            raise VectorBackendError(
                "AI_PROVIDER_QDRANT_URL is required when vector backend is 'qdrant'"
            )
        return self._settings.qdrant_url.rstrip("/")

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        env_key_name = self._settings.qdrant_api_key_env
        if env_key_name:
            api_key = os.getenv(env_key_name)
            if not api_key:
                raise VectorBackendError(
                    f"Required Qdrant API key env '{env_key_name}' is missing"
                )
            headers["api-key"] = api_key
        return headers

    def _validate_dimension(self, vector: Sequence[float]) -> None:
        if len(vector) != self._settings.vector_dimension:
            raise VectorBackendError(
                "Vector dimension mismatch: "
                f"expected {self._settings.vector_dimension}, got {len(vector)}"
            )
