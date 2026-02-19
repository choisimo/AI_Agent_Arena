from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.dependencies import get_container
from app.container import AppContainer
from app.dto.integration_dto import IntegrationRelayRequest, IntegrationTargetInfo

router = APIRouter(prefix="/integrations", tags=["Integrations"])


@router.get("")
async def list_integrations(
    container: AppContainer = Depends(get_container),
) -> dict:
    targets = container.integration_service.list_targets(force_reload=False)
    return {
        "count": len(targets),
        "data": [IntegrationTargetInfo.model_validate(target.model_dump()).model_dump() for target in targets],
    }


@router.post("/{target_id}/relay")
async def relay_integration(
    target_id: str,
    request: IntegrationRelayRequest,
    container: AppContainer = Depends(get_container),
) -> dict:
    return await container.integration_service.relay(target_id=target_id, request=request)
