from fastapi import APIRouter, HTTPException

from src.dto import HealthCheckDTO
from src.service import ModelService, ProviderService

router = APIRouter()

_provider_service: ProviderService | None = None
_model_service: ModelService | None = None


def init_routes(provider_service: ProviderService, model_service: ModelService):
    global _provider_service, _model_service
    _provider_service = provider_service
    _model_service = model_service


@router.get("/health", response_model=HealthCheckDTO)
async def health_check():
    if not _provider_service or not _model_service:
        raise HTTPException(status_code=500, detail="Service not initialized")
    
    cache_info = _model_service.get_cache_info()
    
    return HealthCheckDTO(
        status="healthy",
        providers=_provider_service.list_providers(),
        models_count=cache_info["models_count"],
        cache_age=cache_info["cache_age"],
    )


@router.post("/models/refresh")
async def refresh_models(force: bool = False):
    if not _model_service:
        raise HTTPException(status_code=500, detail="Service not initialized")
    
    try:
        models = await _model_service.refresh_models(force=force)
        return {
            "status": "success",
            "models_count": len(models),
            "forced": force,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/providers")
async def list_providers():
    if not _provider_service:
        raise HTTPException(status_code=500, detail="Service not initialized")
    
    providers = _provider_service.list_providers()
    return {"providers": providers}


@router.get("/providers/{provider_id}")
async def get_provider(provider_id: str):
    if not _provider_service:
        raise HTTPException(status_code=500, detail="Service not initialized")
    
    info = _provider_service.get_provider_info(provider_id)
    if not info:
        raise HTTPException(status_code=404, detail=f"Provider '{provider_id}' not found")
    
    return info


@router.get("/models/deprecated")
async def get_deprecated_models():
    if not _model_service:
        raise HTTPException(status_code=500, detail="Service not initialized")
    
    deprecated = _model_service.get_deprecated_models()
    return {
        "deprecated_models": [
            {
                "id": f"{m.provider_id}/{m.id}",
                "name": m.name,
                "deprecation_date": m.deprecation_date,
            }
            for m in deprecated
        ]
    }
