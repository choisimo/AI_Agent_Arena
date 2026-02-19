"""Providers controller: list available providers and models."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..middleware.auth import require_api_key
from ..providers.factory import create_model_registry, create_provider_chain
from ..services.provider_resolver import get_provider_resolver
from ..utils.response import listed, ok

router = APIRouter(prefix="/providers", tags=["Providers"])


@router.get("")
async def list_providers(api_key=Depends(require_api_key)) -> dict:
    chain = create_provider_chain()
    return listed(chain._topology.summary())


@router.get("/models")
async def list_available_models(api_key=Depends(require_api_key)) -> dict:
    resolver = get_provider_resolver()
    models = await resolver.list_available()
    return listed(models, {"total": len(models)})


@router.post("/models/refresh")
async def refresh_models(api_key=Depends(require_api_key)) -> dict:
    registry = create_model_registry()
    await registry.refresh(force=True)
    active = registry.get_active()
    return ok({
        "refreshed": True,
        "active_models": len(active),
    })
