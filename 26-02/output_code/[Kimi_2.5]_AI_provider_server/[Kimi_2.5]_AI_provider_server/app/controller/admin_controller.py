"""
Admin Controller

Administrative endpoints for:
- Health checks
- Model management
- Provider status
- Configuration
"""

from typing import Any, Dict, List
from datetime import datetime

from fastapi import APIRouter, HTTPException

from app.service.provider_service import get_provider_service, init_provider_service
from app.service.ai_service import get_ai_service
from app.repository import get_model_cache_repository, get_session_repository
from app.domain.models import ProviderStatus


router = APIRouter(prefix="/admin")


@router.get("/health")
async def health_check():
    """
    Basic health check endpoint
    """
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0",
    }


@router.get("/ready")
async def readiness_check():
    """
    Readiness check - verifies all services are ready
    """
    try:
        provider_service = get_provider_service()
        providers = await provider_service.get_all_providers()
        
        healthy_providers = [
            pid for pid, p in providers.items()
            if p.status == ProviderStatus.CONNECTED
        ]
        
        # Check if we have at least one healthy provider
        if not healthy_providers:
            return {
                "status": "not_ready",
                "reason": "No healthy providers available",
                "providers_total": len(providers),
                "providers_healthy": len(healthy_providers),
            }
        
        return {
            "status": "ready",
            "providers_total": len(providers),
            "providers_healthy": len(healthy_providers),
            "healthy_provider_ids": healthy_providers,
        }
    
    except Exception as e:
        return {
            "status": "not_ready",
            "reason": str(e),
        }


@router.get("/providers")
async def list_providers():
    """
    List all configured providers with their status
    """
    try:
        provider_service = get_provider_service()
        providers = await provider_service.get_all_providers()
        
        return {
            "providers": [
                {
                    "id": p.id,
                    "name": p.name,
                    "base_url": p.base_url,
                    "status": p.status.value,
                    "models_count": len(p.models),
                    "available_models_count": len(p.available_models),
                    "deprecated_models_count": len(p.deprecated_models),
                    "last_health_check": p.last_health_check.isoformat() if p.last_health_check else None,
                    "error_count": p.error_count,
                    "last_error": p.last_error,
                    "is_connected": p.is_connected,
                }
                for p in providers.values()
            ],
            "total": len(providers),
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/providers/{provider_id}/health")
async def check_provider_health(provider_id: str):
    """
    Check specific provider health
    """
    try:
        provider_service = get_provider_service()
        is_healthy = await provider_service.check_provider_health(provider_id)
        
        provider = await provider_service.get_provider(provider_id)
        
        return {
            "provider_id": provider_id,
            "healthy": is_healthy,
            "status": provider.status.value if provider else "unknown",
            "last_health_check": provider.last_health_check.isoformat() if provider and provider.last_health_check else None,
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/providers/{provider_id}/models")
async def get_provider_models(provider_id: str):
    """
    Get all models for a specific provider
    """
    try:
        provider_service = get_provider_service()
        provider = await provider_service.get_provider(provider_id)
        
        if not provider:
            raise HTTPException(status_code=404, detail=f"Provider '{provider_id}' not found")
        
        return {
            "provider_id": provider_id,
            "models": [
                model.to_dict()
                for model in provider.models.values()
            ],
            "total": len(provider.models),
            "available": len(provider.available_models),
            "deprecated": len(provider.deprecated_models),
        }
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/models/refresh")
async def refresh_models():
    """
    Force refresh of all models from providers
    """
    try:
        provider_service = get_provider_service()
        results = await provider_service.refresh_all_models(force=True)
        
        return {
            "status": "success",
            "refreshed_at": datetime.utcnow().isoformat(),
            "providers": results,
            "total_models": sum(
                count for count in results.values()
                if count > 0
            ),
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/providers/{provider_id}/models/refresh")
async def refresh_provider_models(provider_id: str):
    """
    Force refresh models for a specific provider
    """
    try:
        provider_service = get_provider_service()
        count = await provider_service.refresh_models(provider_id, force=True)
        
        return {
            "provider_id": provider_id,
            "models_count": count,
            "refreshed_at": datetime.utcnow().isoformat(),
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/models")
async def list_all_models():
    """
    List all models across all providers
    """
    try:
        provider_service = get_provider_service()
        models = await provider_service.get_all_models(include_deprecated=True)
        
        return {
            "models": [
                {
                    "id": model.full_id,
                    "name": model.name,
                    "provider_id": model.provider_id,
                    "status": model.status.value,
                    "context_length": model.context_length,
                    "capabilities": model.capabilities.to_dict(),
                    "pricing": model.pricing.to_dict(),
                    "is_available": model.is_available,
                    "is_deprecated": model.is_deprecated,
                }
                for model in models.values()
            ],
            "total": len(models),
            "available": sum(
                1 for m in models.values()
                if m.is_available and not m.is_deprecated
            ),
            "deprecated": sum(
                1 for m in models.values()
                if m.is_deprecated
            ),
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions")
async def list_sessions(limit: int = 50, offset: int = 0):
    """
    List chat sessions
    """
    try:
        session_repo = get_session_repository()
        sessions = await session_repo.list_sessions(limit=limit, offset=offset)
        
        return {
            "sessions": [
                {
                    "id": s.id,
                    "title": s.title,
                    "message_count": len(s.messages),
                    "model_id": s.model_id,
                    "provider_id": s.provider_id,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                    "updated_at": s.updated_at.isoformat() if s.updated_at else None,
                }
                for s in sessions
            ],
            "total": len(sessions),
            "limit": limit,
            "offset": offset,
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions/{session_id}")
async def get_session(session_id: str):
    """
    Get specific session details
    """
    try:
        session_repo = get_session_repository()
        session = await session_repo.get_by_id(session_id)
        
        if not session:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
        
        return {
            "id": session.id,
            "title": session.title,
            "messages": [
                msg.to_openai_format()
                for msg in session.messages
            ],
            "model_id": session.model_id,
            "provider_id": session.provider_id,
            "created_at": session.created_at.isoformat() if session.created_at else None,
            "updated_at": session.updated_at.isoformat() if session.updated_at else None,
        }
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """
    Delete a chat session
    """
    try:
        session_repo = get_session_repository()
        deleted = await session_repo.delete(session_id)
        
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
        
        return {
            "status": "deleted",
            "session_id": session_id,
        }
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/cache/invalidate")
async def invalidate_cache():
    """
    Invalidate model cache
    """
    try:
        cache_repo = get_model_cache_repository()
        await cache_repo.invalidate()
        
        return {
            "status": "success",
            "message": "Model cache invalidated",
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/config")
async def get_configuration():
    """
    Get current configuration (excluding sensitive values)
    """
    from app.config.settings import get_config
    
    try:
        config = get_config()
        
        # Sanitize sensitive data
        providers = []
        for p in config.providers:
            provider_dict = {
                "id": p.id,
                "name": p.name,
                "enabled": p.enabled,
                "base_url": p.base_url,
                "api_base": p.api_base,
                "timeout": p.timeout,
                "auth_type": p.auth.type if p.auth else "none",
                "models_refresh_interval": p.models_refresh_interval,
                "retry_attempts": p.retry_attempts,
                "rate_limit_rpm": p.rate_limit_rpm,
                "priority": p.priority,
            }
            providers.append(provider_dict)
        
        return {
            "server": {
                "host": config.server.host,
                "port": config.server.port,
                "debug": config.server.debug,
            },
            "providers": providers,
            "model_filter": {
                "exclude_deprecated": config.model_filter.exclude_deprecated,
                "exclude_untested": config.model_filter.exclude_untested,
                "supported_modalities": config.model_filter.supported_modalities,
            },
            "cache": {
                "type": config.cache.type,
                "ttl": config.cache.ttl,
                "max_size": config.cache.max_size,
            },
            "mcp": {
                "enabled": config.mcp.enabled,
                "server_name": config.mcp.server_name,
                "http_path": config.mcp.http_path,
            },
            "agent": {
                "enabled": config.agent.enabled,
                "max_iterations": config.agent.max_iterations,
            },
            "vector_db": {
                "enabled": config.vector_db.enabled,
                "type": config.vector_db.type,
            },
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stats")
async def get_statistics():
    """
    Get server statistics
    """
    try:
        provider_service = get_provider_service()
        session_repo = get_session_repository()
        
        providers = await provider_service.get_all_providers()
        sessions = await session_repo.list_sessions(limit=10000)
        
        # Calculate statistics
        total_models = sum(len(p.models) for p in providers.values())
        available_models = sum(
            len(p.available_models) for p in providers.values()
        )
        healthy_providers = sum(
            1 for p in providers.values()
            if p.status == ProviderStatus.CONNECTED
        )
        
        return {
            "providers": {
                "total": len(providers),
                "healthy": healthy_providers,
                "unhealthy": len(providers) - healthy_providers,
            },
            "models": {
                "total": total_models,
                "available": available_models,
                "deprecated": total_models - available_models,
            },
            "sessions": {
                "total": len(sessions),
            },
            "timestamp": datetime.utcnow().isoformat(),
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
