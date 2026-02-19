"""
Models controller for listing available models.
"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Any

from services.ai_service import get_provider_service
from dto.api_dto import ProviderListResponseDto, OpenAIModelsResponseDto
from config.settings import get_settings


router = APIRouter()


@router.get("/models")
async def list_models() -> Dict[str, Any]:
    """List all available models from all providers."""
    try:
        provider_service = get_provider_service()
        models = await provider_service.get_available_models()

        # Convert to OpenAI format
        openai_models = []
        for model in models:
            openai_models.append({
                "id": model.id,
                "object": "model",
                "created": int(model.last_updated.timestamp()),
                "owned_by": model.provider,
            })

        response_dto = OpenAIModelsResponseDto(models=openai_models)
        return response_dto.to_openai_format()

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list models: {str(e)}")


@router.get("/models/{model_id}")
async def get_model(model_id: str) -> Dict[str, Any]:
    """Get information about a specific model."""
    try:
        provider_service = get_provider_service()
        resolved_model = await provider_service.resolve_model(model_id)

        # For simplicity, return basic model info
        return {
            "id": resolved_model,
            "object": "model",
            "created": int(datetime.utcnow().timestamp()),
            "owned_by": "ai_provider_server",
        }

    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Model {model_id} not found")


@router.get("/providers")
async def list_providers() -> Dict[str, Any]:
    """List all configured providers (development endpoint)."""
    try:
        provider_service = get_provider_service()
        providers = await provider_service.list_providers()

        provider_data = [p.to_dict() for p in providers]

        response_dto = ProviderListResponseDto(
            providers=provider_data,
            meta={"count": len(provider_data)}
        )

        return response_dto.model_dump()

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list providers: {str(e)}")
