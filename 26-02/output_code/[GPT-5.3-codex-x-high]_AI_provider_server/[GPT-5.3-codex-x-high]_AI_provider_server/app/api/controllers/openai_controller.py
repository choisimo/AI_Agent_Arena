from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.dependencies import get_container
from app.container import AppContainer
from app.dto.openai_dto import ChatCompletionRequest, ModelListResponse

router = APIRouter(prefix="/v1", tags=["OpenAI Compatible"])


@router.get("/models", response_model=ModelListResponse)
async def list_models(
    container: AppContainer = Depends(get_container),
) -> ModelListResponse:
    models = await container.openai_gateway_service.list_models()
    return ModelListResponse(data=models)


@router.get("/models/{model_id}")
async def get_model(
    model_id: str,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    return await container.openai_gateway_service.get_model(model_id)


@router.post("/chat/completions")
async def chat_completions(
    request: ChatCompletionRequest,
    container: AppContainer = Depends(get_container),
) -> Any:
    if request.stream:
        stream = await container.openai_gateway_service.stream_chat_completions(request)
        return StreamingResponse(
            stream,
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )

    return await container.openai_gateway_service.chat_completions(request)
