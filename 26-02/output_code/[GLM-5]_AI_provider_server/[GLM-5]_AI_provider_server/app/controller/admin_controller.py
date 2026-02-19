"""Admin controller for management endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.dto.base import HealthResponse, SuccessResponse
from app.service.model_registry import ModelRegistry, get_model_registry
from app.providers.registry import get_provider_registry

router = APIRouter(prefix="/admin", tags=["Admin"])


def get_registry_dep() -> ModelRegistry:
    """Dependency for model registry."""
    return get_model_registry()


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Health check endpoint."""
    return HealthResponse(
        status="ok",
        components={
            "registry": "ok",
            "providers": "ok",
        },
    )


@router.get("/ready")
async def readiness_check(
    registry: Annotated[ModelRegistry, Depends(get_registry_dep)],
) -> dict:
    """Readiness check endpoint."""
    models = registry.get_all_models()
    providers = registry.get_all_providers()
    
    return {
        "status": "ready",
        "models_count": len(models),
        "providers_count": len(providers),
        "free_models_count": len(registry.get_free_models()),
    }


@router.post("/models/refresh")
async def refresh_models(
    registry: Annotated[ModelRegistry, Depends(get_registry_dep)],
) -> dict:
    """Force refresh model registry."""
    providers = await registry.refresh(force=True)
    
    return {
        "success": True,
        "providers_count": len(providers),
        "models_count": len(registry.get_all_models()),
        "free_models_count": len(registry.get_free_models()),
    }


@router.get("/providers")
async def list_providers(
    registry: Annotated[ModelRegistry, Depends(get_registry_dep)],
) -> list[dict]:
    """List all providers."""
    providers = registry.get_all_providers()
    return [p.to_dict() for p in providers]


@router.get("/providers/{provider_id}")
async def get_provider(
    provider_id: str,
    registry: Annotated[ModelRegistry, Depends(get_registry_dep)],
) -> dict:
    """Get a specific provider."""
    provider = registry.get_provider(provider_id)
    if not provider:
        return {"error": f"Provider '{provider_id}' not found"}
    
    return {
        **provider.to_dict(),
        "models": [m.to_openai_format() for m in provider.available_models],
    }


@router.get("/models")
async def list_all_models(
    registry: Annotated[ModelRegistry, Depends(get_registry_dep)],
    is_free: bool | None = None,
) -> dict:
    """List all models with optional filtering."""
    if is_free:
        models = registry.get_free_models()
    else:
        models = registry.get_all_models()
    
    return {
        "total": len(models),
        "models": [
            {
                "id": f"{m.provider_id}/{m.id}",
                "name": m.name,
                "provider_id": m.provider_id,
                "is_free": m.is_free,
                "status": m.status,
                "context_length": m.context_window.max_input_tokens,
                "capabilities": {
                    "text": m.capabilities.supports_text,
                    "vision": m.capabilities.supports_vision,
                    "audio": m.capabilities.supports_audio,
                    "tool_call": m.capabilities.supports_tool_call,
                },
            }
            for m in models
        ],
    }
