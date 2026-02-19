from __future__ import annotations

from fastapi import APIRouter, Depends

from app.middleware.auth import require_admin
from app.services.model_registry_service import ModelRegistryService
from app.services.provider_manager_service import ProviderManagerService


router = APIRouter()


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.get("/ready")
async def ready(
    _: None = Depends(require_admin),
    registry: ModelRegistryService = Depends(),
    providers: ProviderManagerService = Depends(),
):
    await registry.refresh_from_models_dev(providers.load_configs(), force=False)
    models = registry.list_models(include_deprecated=False)
    return {"status": "ready", "models_count": len(models)}


@router.post("/models/refresh")
async def refresh_models(
    _: None = Depends(require_admin),
    registry: ModelRegistryService = Depends(),
    providers: ProviderManagerService = Depends(),
):
    await registry.refresh_from_models_dev(providers.load_configs(), force=True)
    models = registry.list_models(include_deprecated=True)
    free_models = [m for m in models if m.is_free and m.status != "deprecated"]
    return {
        "total_models": len(models),
        "free_models": len(free_models),
        "free_model_ids": [m.id for m in free_models],
    }


@router.get("/providers")
async def list_providers(
    _: None = Depends(require_admin),
    providers: ProviderManagerService = Depends(),
):
    cfgs = providers.load_configs()
    return {
        "providers": [
            {
                "id": p.id,
                "type": p.type,
                "base_url": p.base_url,
                "enabled": p.enabled,
                "auth": {"type": p.auth.type, "secret_key_ref": p.auth.secret_key_ref},
                "model_discovery": p.model_discovery.model_dump(),
            }
            for p in cfgs
        ]
    }
