from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.adapter.opencode_adapter import get_opencode_adapter
from app.middleware.auth import admin_auth_dependency
from app.repository.model_registry import get_model_registry
from app.repository.provider_registry import get_provider_registry
from app.service.auth_service import get_auth_service
from app.service.provider_service import get_provider_service

router = APIRouter(prefix="/admin", tags=["Admin"])


# ---- Models ----

@router.get("/models")
async def list_all_models() -> dict[str, Any]:
    registry = get_model_registry()
    await registry.refresh()
    all_models = registry.get_all()
    free_models = registry.get_free()
    active_models = registry.get_active()

    return {
        "total": len(all_models),
        "active": len(active_models),
        "free": len(free_models),
        "models": {
            model_id: {
                "name": m.name,
                "provider_id": m.provider_id,
                "is_free": m.is_free,
                "context_length": m.context_length,
                "status": m.status.value,
                "capabilities": m.capabilities,
                "cost": {"input": m.input_cost, "output": m.output_cost},
            }
            for model_id, m in all_models.items()
            if "/" in model_id  # Only show qualified IDs
        },
    }


@router.post("/models/refresh")
async def refresh_models() -> dict[str, Any]:
    registry = get_model_registry()
    models = await registry.refresh(force=True)
    free_models = registry.get_free()
    return {
        "total_models": len(models),
        "free_models": len(free_models),
        "free_model_ids": [k for k in free_models if "/" in k],
    }


# ---- Providers ----

@router.get("/providers")
async def list_providers() -> dict[str, Any]:
    provider_registry = get_provider_registry()
    provider_service = get_provider_service()

    # Also fetch live data from serve
    try:
        serve_providers = await provider_service.get_providers_from_serve()
    except Exception:
        serve_providers = []

    static_providers = provider_registry.get_all()

    return {
        "static_providers": {
            pid: {
                "name": p.name,
                "status": p.status.value,
                "auth_type": p.auth_type.value,
                "priority": p.priority,
                "models_count": len(p.models),
            }
            for pid, p in static_providers.items()
        },
        "serve_providers": serve_providers,
    }


# ---- API Keys ----

class CreateKeyRequest(BaseModel):
    name: str = Field(default="", max_length=200)


@router.post("/keys")
async def create_api_key(
    request: CreateKeyRequest,
    _admin: bool = Depends(admin_auth_dependency),
) -> dict[str, Any]:
    service = get_auth_service()
    result = await service.create_key(request.name)
    return {"data": result}


@router.get("/keys")
async def list_api_keys(
    _admin: bool = Depends(admin_auth_dependency),
) -> dict[str, Any]:
    service = get_auth_service()
    keys = await service.list_keys()
    return {"data": keys, "meta": {"total": len(keys)}}


@router.delete("/keys/{key_id}")
async def delete_api_key(
    key_id: str,
    _admin: bool = Depends(admin_auth_dependency),
) -> dict[str, Any]:
    service = get_auth_service()
    deleted = await service.delete_key(key_id)
    return {"data": {"action": "deleted" if deleted else "not_found", "id": key_id}}


@router.post("/keys/{key_id}/revoke")
async def revoke_api_key(
    key_id: str,
    _admin: bool = Depends(admin_auth_dependency),
) -> dict[str, Any]:
    service = get_auth_service()
    revoked = await service.revoke_key(key_id)
    return {"data": {"action": "revoked" if revoked else "not_found", "id": key_id}}


# ---- Config ----

@router.get("/config")
async def get_config() -> dict[str, Any]:
    adapter = get_opencode_adapter()
    try:
        config = await adapter.get_config()
        return {"data": config}
    except Exception as e:
        return {"error": str(e)}


@router.get("/agents")
async def get_agents() -> dict[str, Any]:
    adapter = get_opencode_adapter()
    try:
        agents = await adapter.get_agents()
        return {"data": agents}
    except Exception as e:
        return {"error": str(e)}
