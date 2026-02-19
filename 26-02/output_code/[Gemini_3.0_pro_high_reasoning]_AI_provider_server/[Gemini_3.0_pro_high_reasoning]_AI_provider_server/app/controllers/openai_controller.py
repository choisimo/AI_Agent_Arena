from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from app.models.domain import ChatCompletionRequest, ModelInfo
from app.services.ai_service import model_service, completion_service
from typing import List, Dict, Any

router = APIRouter()

@router.get("/models")
async def list_models():
    models = await model_service.get_all_models()
    return {
        "object": "list",
        "data": [m.to_openai_format() for m in models]
    }

@router.get("/models/{model:path}")
async def retrieve_model(model: str):
    m = await model_service.get_model(model)
    if not m:
        raise HTTPException(status_code=404, detail="Model not found")
    return m.to_openai_format()

@router.post("/chat/completions")
async def create_chat_completion(request: ChatCompletionRequest):
    try:
        if request.stream:
            return StreamingResponse(
                completion_service.create_chat_completion_stream(request),
                media_type="text/event-stream"
            )
        else:
            return await completion_service.create_chat_completion(request)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
