from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.dependencies import get_container
from app.container import AppContainer
from app.dto.vector_dto import VectorSearchRequest, VectorSearchResult, VectorUpsertRequest

router = APIRouter(prefix="/vector", tags=["Vector"])


@router.post("/upsert")
async def upsert_vectors(
    request: VectorUpsertRequest,
    container: AppContainer = Depends(get_container),
) -> dict[str, int]:
    upserted = await container.vector_service.upsert(request)
    return {"upserted": upserted}


@router.post("/search", response_model=list[VectorSearchResult])
async def search_vectors(
    request: VectorSearchRequest,
    container: AppContainer = Depends(get_container),
) -> list[VectorSearchResult]:
    return await container.vector_service.search(request)
