"""Chat completion controller - OpenAI compatible API."""

from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.dto.chat import (
    ChatCompletionRequest,
    ChatCompletionResponse,
)
from app.dto.provider import ModelListResponse
from app.providers.base import AuthError, ProviderError, RateLimitError
from app.service.chat_service import ChatService, get_chat_service
from app.service.model_registry import get_model_registry

router = APIRouter(tags=["Chat"])


def get_chat_service_dep() -> ChatService:
    """Dependency for chat service."""
    return get_chat_service()


@router.get("/models", response_model=ModelListResponse)
async def list_models() -> ModelListResponse:
    """List available models (OpenAI compatible)."""
    registry = get_model_registry()
    models = registry.get_free_models()
    
    return ModelListResponse(
        object="list",
        data=[m.to_openai_format() for m in models],
    )


@router.get("/models/{model_id}")
async def get_model(model_id: str) -> dict:
    """Get a specific model."""
    registry = get_model_registry()
    model = registry.get_model(model_id)
    
    if not model:
        raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
    
    return model.to_openai_format()


@router.post("/chat/completions", response_model=ChatCompletionResponse)
async def chat_completions(
    request: ChatCompletionRequest,
    service: Annotated[ChatService, Depends(get_chat_service_dep)],
):
    """Create a chat completion (OpenAI compatible)."""
    try:
        if request.stream:
            return StreamingResponse(
                stream_chat_completion(request, service),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                },
            )
        
        return await service.complete(request)
    
    except AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except RateLimitError as e:
        raise HTTPException(
            status_code=429,
            detail=str(e),
            headers={"Retry-After": str(e.retry_after)},
        )
    except ProviderError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")


async def stream_chat_completion(
    request: ChatCompletionRequest,
    service: ChatService,
) -> AsyncGenerator[str, None]:
    """Stream chat completion response."""
    try:
        async for chunk in service.complete_stream(request):
            yield chunk
    except Exception as e:
        import json
        error_data = {
            "error": {
                "message": str(e),
                "type": type(e).__name__,
            }
        }
        yield f"data: {json.dumps(error_data)}\n\n"
