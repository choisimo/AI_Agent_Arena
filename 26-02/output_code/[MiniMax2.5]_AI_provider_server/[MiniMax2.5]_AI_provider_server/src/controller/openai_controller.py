import time
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from src.dto import ChatCompletionRequestDTO, ModelListDTO
from src.service import ModelService, ProviderService

router = APIRouter()

_provider_service: ProviderService | None = None
_model_service: ModelService | None = None


def init_routes(provider_service: ProviderService, model_service: ModelService):
    global _provider_service, _model_service
    _provider_service = provider_service
    _model_service = model_service


@router.get("/models", response_model=ModelListDTO)
async def list_models(free_only: bool = False):
    if not _model_service:
        raise HTTPException(status_code=500, detail="Service not initialized")
    
    await _model_service.refresh_models()
    return _model_service.list_models_as_openai_format(free_only=free_only)


@router.get("/models/{model_id}")
async def get_model(model_id: str):
    if not _model_service:
        raise HTTPException(status_code=500, detail="Service not initialized")
    
    await _model_service.refresh_models()
    model = _model_service.get_model_as_openai_format(model_id)
    
    if not model:
        raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
    
    return model


@router.post("/chat/completions")
async def chat_completions(request: ChatCompletionRequestDTO):
    if not _provider_service or not _model_service:
        raise HTTPException(status_code=500, detail="Service not initialized")
    
    await _model_service.refresh_models()
    
    model = _model_service.get_model(request.model)
    if not model:
        raise HTTPException(status_code=404, detail=f"Model '{request.model}' not found")
    
    if model.deprecated:
        raise HTTPException(
            status_code=410,
            detail=f"Model '{request.model}' is deprecated. Please use a different model."
        )
    
    messages = [{"role": m.role, "content": m.content} for m in request.messages]
    
    kwargs = {}
    if request.temperature is not None:
        kwargs["temperature"] = request.temperature
    if request.max_tokens is not None:
        kwargs["max_tokens"] = request.max_tokens
    if request.top_p is not None:
        kwargs["top_p"] = request.top_p
    if request.stop is not None:
        kwargs["stop"] = request.stop
    if request.tools:
        kwargs["tools"] = request.tools
    if request.tool_choice:
        kwargs["tool_choice"] = request.tool_choice
    if request.presence_penalty is not None:
        kwargs["presence_penalty"] = request.presence_penalty
    if request.frequency_penalty is not None:
        kwargs["frequency_penalty"] = request.frequency_penalty
    if request.user:
        kwargs["user"] = request.user

    try:
        if request.stream:
            generator = await _provider_service.stream_chat_completion(
                request.model, messages, **kwargs
            )
            return StreamingResponse(
                generator,
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                },
            )
        
        result = await _provider_service.get_chat_completion(
            request.model, messages, **kwargs
        )
        return result
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"API error: {str(e)}")
