"""
Provider Controller Layer

HTTP endpoints for provider and model management.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Path, BackgroundTasks
from fastapi.responses import JSONResponse

from dtos.provider import (
    ProviderCreateRequest,
    ProviderUpdateRequest,
    ModelCreateRequest,
    ModelUpdateRequest,
    ModelListRequest,
    ProviderSyncRequest,
    ProviderResponse,
    ModelResponse,
    ProviderListResponse,
    ModelListResponse,
    ProviderSyncResponse,
    ProviderHealthResponse,
    TopologyAnalysisResponse,
    ErrorResponse,
)
from services.provider import ProviderService
from utils.dependencies import get_provider_service
from utils.logger import get_logger
from utils.errors import ProviderError, ModelError, ValidationError

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1/providers", tags=["providers"])


@router.post("/", response_model=ProviderResponse, status_code=201)
async def create_provider(
    request: ProviderCreateRequest,
    service: ProviderService = Depends(get_provider_service),
) -> ProviderResponse:
    """Create a new provider."""
    try:
        return await service.create_provider(request)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ProviderError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error creating provider: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/", response_model=ProviderListResponse)
async def list_providers(
    enabled_only: bool = Query(default=False, description="Filter enabled providers only"),
    service: ProviderService = Depends(get_provider_service),
) -> ProviderListResponse:
    """List all providers."""
    try:
        return await service.get_all_providers(enabled_only=enabled_only)
    except Exception as e:
        logger.error(f"Unexpected error listing providers: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/{provider_name}", response_model=ProviderResponse)
async def get_provider(
    provider_name: str = Path(..., description="Provider name"),
    service: ProviderService = Depends(get_provider_service),
) -> ProviderResponse:
    """Get provider by name."""
    try:
        provider = await service.get_provider(provider_name)
        if not provider:
            raise HTTPException(status_code=404, detail=f"Provider '{provider_name}' not found")
        return provider
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error getting provider {provider_name}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.put("/{provider_name}", response_model=ProviderResponse)
async def update_provider(
    provider_name: str = Path(..., description="Provider name"),
    request: ProviderUpdateRequest = ...,
    service: ProviderService = Depends(get_provider_service),
) -> ProviderResponse:
    """Update provider."""
    try:
        provider = await service.update_provider(provider_name, request)
        if not provider:
            raise HTTPException(status_code=404, detail=f"Provider '{provider_name}' not found")
        return provider
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error updating provider {provider_name}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete("/{provider_name}")
async def delete_provider(
    provider_name: str = Path(..., description="Provider name"),
    service: ProviderService = Depends(get_provider_service),
) -> JSONResponse:
    """Delete provider."""
    try:
        success = await service.delete_provider(provider_name)
        if not success:
            raise HTTPException(status_code=404, detail=f"Provider '{provider_name}' not found")
        return JSONResponse(content={"message": f"Provider '{provider_name}' deleted successfully"})
    except ProviderError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error deleting provider {provider_name}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/{provider_name}/sync", response_model=ProviderSyncResponse)
async def sync_provider_models(
    provider_name: str = Path(..., description="Provider name"),
    request: ProviderSyncRequest = ...,
    background_tasks: BackgroundTasks = BackgroundTasks(),
    service: ProviderService = Depends(get_provider_service),
) -> ProviderSyncResponse:
    """Sync models from provider."""
    try:
        # Update request with provider name
        request.provider_name = provider_name
        return await service.sync_provider_models(request)
    except ProviderError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error syncing provider {provider_name}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/{provider_name}/health", response_model=ProviderHealthResponse)
async def check_provider_health(
    provider_name: str = Path(..., description="Provider name"),
    service: ProviderService = Depends(get_provider_service),
) -> ProviderHealthResponse:
    """Check provider health."""
    try:
        return await service.check_provider_health(provider_name)
    except Exception as e:
        logger.error(f"Unexpected error checking health for provider {provider_name}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/{provider_name}/models", response_model=ModelListResponse)
async def list_provider_models(
    provider_name: str = Path(..., description="Provider name"),
    service: ProviderService = Depends(get_provider_service),
) -> ModelListResponse:
    """List models for a specific provider."""
    try:
        request = ModelListRequest(provider=provider_name, limit=1000)
        return await service.list_models(request)
    except Exception as e:
        logger.error(f"Unexpected error listing models for provider {provider_name}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


# Model endpoints

@router.post("/{provider_name}/models", response_model=ModelResponse, status_code=201)
async def create_model(
    provider_name: str = Path(..., description="Provider name"),
    request: ModelCreateRequest = ...,
    service: ProviderService = Depends(get_provider_service),
) -> ModelResponse:
    """Create a new model for a provider."""
    try:
        # Set provider from path
        request.provider = provider_name
        return await service.create_model(request)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ModelError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error creating model: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/models/{model_id}", response_model=ModelResponse)
async def get_model(
    model_id: str = Path(..., description="Model ID"),
    service: ProviderService = Depends(get_provider_service),
) -> ModelResponse:
    """Get model by ID."""
    try:
        model = await service.get_model(model_id)
        if not model:
            raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
        return model
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error getting model {model_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/models", response_model=ModelListResponse)
async def list_models(
    provider: Optional[str] = Query(default=None, description="Filter by provider"),
    capability: Optional[str] = Query(default=None, description="Filter by capability"),
    status: Optional[str] = Query(default=None, description="Filter by status"),
    include_deprecated: bool = Query(default=False, description="Include deprecated models"),
    limit: int = Query(default=100, ge=1, le=1000, description="Number of models to return"),
    offset: int = Query(default=0, ge=0, description="Number of models to skip"),
    service: ProviderService = Depends(get_provider_service),
) -> ModelListResponse:
    """List models with filters."""
    try:
        from dtos.provider import ModelCapability, ModelStatus
        
        request = ModelListRequest(
            provider=provider,
            capability=ModelCapability(capability) if capability else None,
            status=ModelStatus(status) if status else None,
            include_deprecated=include_deprecated,
            limit=limit,
            offset=offset,
        )
        return await service.list_models(request)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error listing models: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.put("/models/{model_id}", response_model=ModelResponse)
async def update_model(
    model_id: str = Path(..., description="Model ID"),
    request: ModelUpdateRequest = ...,
    service: ProviderService = Depends(get_provider_service),
) -> ModelResponse:
    """Update model."""
    try:
        model = await service.update_model(model_id, request)
        if not model:
            raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
        return model
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error updating model {model_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete("/models/{model_id}")
async def delete_model(
    model_id: str = Path(..., description="Model ID"),
    service: ProviderService = Depends(get_provider_service),
) -> JSONResponse:
    """Delete model."""
    try:
        success = await service.delete_model(model_id)
        if not success:
            raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
        return JSONResponse(content={"message": f"Model '{model_id}' deleted successfully"})
    except ModelError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error deleting model {model_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


# Topology and management endpoints

@router.get("/topology/analyze", response_model=TopologyAnalysisResponse)
async def analyze_topology(
    service: ProviderService = Depends(get_provider_service),
) -> TopologyAnalysisResponse:
    """Analyze provider topology for conflicts."""
    try:
        return await service.analyze_topology()
    except Exception as e:
        logger.error(f"Unexpected error analyzing topology: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/models/active", response_model=List[ModelResponse])
async def get_active_models(
    service: ProviderService = Depends(get_provider_service),
) -> List[ModelResponse]:
    """Get all active models."""
    try:
        return await service.get_active_models()
    except Exception as e:
        logger.error(f"Unexpected error getting active models: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/models/capability/{capability}", response_model=List[ModelResponse])
async def get_models_by_capability(
    capability: str = Path(..., description="Model capability"),
    service: ProviderService = Depends(get_provider_service),
) -> List[ModelResponse]:
    """Get models with specific capability."""
    try:
        from dtos.provider import ModelCapability
        
        return await service.get_models_by_capability(ModelCapability(capability))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error getting models by capability {capability}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/maintenance/cleanup-deprecated")
async def cleanup_deprecated_models(
    days_old: int = Query(default=30, ge=1, description="Age in days for deprecated models to clean up"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    service: ProviderService = Depends(get_provider_service),
) -> JSONResponse:
    """Clean up deprecated models older than specified days."""
    try:
        removed_count, errors = await service.cleanup_deprecated_models(days_old)
        
        return JSONResponse(content={
            "message": f"Cleanup completed",
            "models_removed": removed_count,
            "errors": len(errors),
            "error_details": errors if errors else None,
        })
    except Exception as e:
        logger.error(f"Unexpected error during cleanup: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


# Health check endpoint
@router.get("/health")
async def providers_health_check(
    service: ProviderService = Depends(get_provider_service),
) -> JSONResponse:
    """Health check for all providers."""
    try:
        providers = await service.get_all_providers(enabled_only=True)
        health_results = []
        
        for provider in providers:
            health = await service.check_provider_health(provider.name)
            health_results.append({
                "provider": provider.name,
                "status": health.status,
                "latency_ms": health.latency_ms,
            })
        
        return JSONResponse(content={
            "status": "healthy" if all(h["status"] == "healthy" for h in health_results) else "degraded",
            "providers": health_results,
            "total_providers": len(providers),
            "healthy_providers": sum(1 for h in health_results if h["status"] == "healthy"),
        })
    except Exception as e:
        logger.error(f"Unexpected error during health check: {e}")
        return JSONResponse(
            status_code=500,
            content={
                "status": "unhealthy",
                "error": str(e),
            }
        )
