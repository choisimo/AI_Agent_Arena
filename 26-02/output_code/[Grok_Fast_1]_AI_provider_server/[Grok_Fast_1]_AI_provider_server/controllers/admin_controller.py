"""
Admin controller for administrative operations.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any

from services.ai_service import get_provider_service
from dto.api_dto import ConfigResponseDto
from config.settings import get_settings


router = APIRouter()


def verify_admin_key(admin_key: str = None) -> bool:
    """Verify admin master key."""
    settings = get_settings()
    if not settings.auth.admin_master_key:
        return False
    return admin_key == settings.auth.admin_master_key


@router.get("/health")
async def admin_health() -> Dict[str, Any]:
    """Admin health check."""
    settings = get_settings()
    provider_service = get_provider_service()

    # Get detailed provider status
    providers = await provider_service.list_providers()
    provider_status = {}
    for provider in providers:
        adapter = await provider_service.get_provider(provider.id)
        is_healthy = await adapter.health_check()
        provider_status[provider.id] = {
            "healthy": is_healthy,
            "enabled": provider.enabled,
            "models": len(provider.models),
        }

    return {
        "status": "ok",
        "server": {
            "version": "1.0.0",
            "environment": settings.environment,
            "uptime": "running",  # Would need to track actual uptime
        },
        "providers": provider_status,
        "redis": {
            "enabled": settings.redis.enabled,
            "connected": settings.redis.enabled,  # Simplified
        },
        "vector_db": {
            "enabled": settings.vector_db.enabled,
        },
        "mcp": {
            "enabled": settings.mcp.enabled,
        },
    }


@router.post("/models/refresh")
async def refresh_models() -> Dict[str, Any]:
    """Force refresh model information from providers."""
    try:
        from services.ai_service import ModelUpdateService
        model_service = ModelUpdateService()
        await model_service.update_models()

        return {
            "status": "success",
            "message": "Model information refreshed",
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Model refresh failed: {str(e)}")


@router.get("/config")
async def get_config(admin_key: str = None) -> Dict[str, Any]:
    """Get server configuration (admin only)."""
    if not verify_admin_key(admin_key):
        raise HTTPException(status_code=403, detail="Invalid admin key")

    settings = get_settings()

    # Return sanitized config (no secrets)
    config = {
        "server": {
            "host": settings.host,
            "port": settings.port,
            "environment": settings.environment,
            "debug": settings.debug,
        },
        "providers": {
            name: {
                "type": provider.type,
                "enabled": provider.enabled,
                "models": provider.models,
                "topology_priority": provider.topology_priority,
                "timeout": provider.timeout,
                "retries": provider.retries,
            }
            for name, provider in settings.enabled_providers.items()
        },
        "redis": {
            "enabled": settings.redis.enabled,
            "host": settings.redis.host,
            "port": settings.redis.port,
            "db": settings.redis.db,
            "ttl_seconds": settings.redis.ttl_seconds,
        },
        "vector_db": {
            "enabled": settings.vector_db.enabled,
            "provider": settings.vector_db.provider,
        },
        "mcp": {
            "enabled": settings.mcp.enabled,
            "http_path": settings.mcp.http_path,
        },
        "features": {
            "chat_ui": settings.chat_ui_enabled,
            "streaming": settings.streaming_enabled,
            "model_auto_update": settings.model_auto_update_enabled,
        },
    }

    response_dto = ConfigResponseDto(config=config)
    return response_dto.model_dump()


@router.post("/providers/{provider_id}/test")
async def test_provider(provider_id: str) -> Dict[str, Any]:
    """Test a provider connection."""
    try:
        provider_service = get_provider_service()
        adapter = await provider_service.get_provider(provider_id)

        # Test basic functionality
        models = await adapter.get_models_cached()
        health = await adapter.health_check()

        return {
            "provider": provider_id,
            "healthy": health,
            "models_count": len(models),
            "models": [model.id for model in models[:5]],  # First 5 models
        }

    except Exception as e:
        return {
            "provider": provider_id,
            "healthy": False,
            "error": str(e),
        }


@router.get("/stats")
async def get_stats() -> Dict[str, Any]:
    """Get server statistics."""
    # In a real implementation, this would track metrics
    return {
        "requests_total": 0,  # Would be tracked
        "requests_per_second": 0.0,
        "active_sessions": 0,
        "memory_usage": "unknown",  # Would use psutil
        "cpu_usage": "unknown",
    }
