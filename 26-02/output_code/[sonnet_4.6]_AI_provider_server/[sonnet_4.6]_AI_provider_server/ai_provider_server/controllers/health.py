"""Health and readiness endpoints."""
from __future__ import annotations

from fastapi import APIRouter

from ..config import get_settings
from ..providers.factory import create_model_registry, create_provider_chain
from ..utils.response import ok

router = APIRouter(tags=["System"])


@router.get("/health")
async def health() -> dict:
    settings = get_settings()
    chain = create_provider_chain()
    available = chain._topology.get_available()

    return ok({
        "status": "ok",
        "providers": {
            "available": [p.provider_id for p in available],
            "topology": chain._topology.summary(),
        },
        "features": {
            "chat_ui": settings.features.chat_ui,
            "mcp": settings.mcp.enabled,
            "auth": settings.auth.auth_enabled,
            "vector_db": settings.vector_db.enabled,
        },
    })


@router.get("/ready")
async def ready() -> dict:
    registry = create_model_registry()
    try:
        models = await registry.refresh()
        active = registry.get_active()
        return ok({
            "status": "ready",
            "models_total": len(models),
            "models_active": len(active),
        })
    except Exception as exc:
        return {"status": "not_ready", "error": str(exc)}


@router.get("/ping")
async def ping() -> dict:
    return {"pong": True}
