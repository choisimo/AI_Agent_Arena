from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter

from app.adapter.opencode_adapter import get_opencode_adapter
from app.config import get_settings
from app.repository.model_registry import get_model_registry
from app.repository.provider_registry import get_provider_registry

router = APIRouter(tags=["System"])


@router.get("/health")
async def health_check() -> dict[str, Any]:
    settings = get_settings()
    adapter = get_opencode_adapter()
    registry = get_provider_registry()

    opencode_health = await adapter.health_check()
    providers = registry.get_all()

    return {
        "status": "ok" if opencode_health.get("connected") else "degraded",
        "opencode": opencode_health,
        "providers": {pid: p.status.value for pid, p in providers.items()},
        "chat_ui": "/ui" if settings.enable_chat_ui else None,
        "mcp": settings.mcp.http_path if settings.mcp.enabled else None,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/ready")
async def readiness_check() -> dict[str, Any]:
    try:
        registry = get_model_registry()
        models = await registry.refresh()
        return {"status": "ready", "models_count": len(models)}
    except Exception as e:
        return {"status": "not_ready", "error": str(e)}
