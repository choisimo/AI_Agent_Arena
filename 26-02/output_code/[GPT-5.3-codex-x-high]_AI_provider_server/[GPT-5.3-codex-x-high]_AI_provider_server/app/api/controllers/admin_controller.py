from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends

from app.api.dependencies import get_container
from app.container import AppContainer
from app.dto.admin_dto import HealthResponse, ReadyResponse, RefreshResponse

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/health", response_model=HealthResponse)
async def health(
    container: AppContainer = Depends(get_container),
) -> HealthResponse:
    providers = container.provider_registry_service.list_enabled_providers()
    stats = await container.model_catalog_service.stats()

    return HealthResponse(
        status="ok",
        timestamp=datetime.now(tz=UTC),
        providers=len(providers),
        active_models=stats["active_models"],
        source_errors=stats["source_errors"],
    )


@router.get("/ready", response_model=ReadyResponse)
async def ready(
    container: AppContainer = Depends(get_container),
) -> ReadyResponse:
    try:
        report = container.provider_registry_service.get_topology_report(force_reload=False)
        snapshot = await container.model_catalog_service.refresh(force=False)
        is_ready = report.valid and bool(snapshot.models)

        return ReadyResponse(
            status="ready" if is_ready else "not_ready",
            details={
                "provider_count": len(
                    container.provider_registry_service.list_enabled_providers(force_reload=False)
                ),
                "catalog_models": len(snapshot.models),
                "topology_valid": report.valid,
                "issues": [issue.model_dump() for issue in report.issues],
                "source_errors": snapshot.source_errors,
            },
        )
    except Exception as exc:  # noqa: BLE001
        return ReadyResponse(status="not_ready", details={"error": str(exc)})


@router.post("/models/refresh", response_model=RefreshResponse)
async def refresh_models(
    container: AppContainer = Depends(get_container),
) -> RefreshResponse:
    snapshot = await container.model_catalog_service.refresh(force=True)
    active_models = snapshot.active_models(include_deprecated=False)

    return RefreshResponse(
        refreshed_at=snapshot.refreshed_at,
        total_models=len(snapshot.models),
        active_models=len(active_models),
        deprecated_models=len(snapshot.models) - len(active_models),
        source_errors=snapshot.source_errors,
    )


@router.get("/providers")
async def list_providers(
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    providers = container.provider_registry_service.ordered_enabled_providers(force_reload=False)
    return {
        "count": len(providers),
        "data": [provider.model_dump() for provider in providers],
    }


@router.get("/topology")
async def topology_report(
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    report = container.provider_registry_service.get_topology_report(force_reload=False)
    return report.model_dump()
