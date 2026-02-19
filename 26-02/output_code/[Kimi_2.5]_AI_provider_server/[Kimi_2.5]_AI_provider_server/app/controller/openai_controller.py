"""
OpenAI-Compatible API Controller

Provides OpenAI API compatible endpoints:
- GET /v1/models - List available models
- POST /v1/chat/completions - Chat completions (streaming and non-streaming)
"""

from typing import Any, Dict, List, Optional
import uuid
import json
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.dto.requests import OpenAIChatRequestDto, ValidationError
from app.service.provider_service import get_provider_service, ModelNotFoundError
from app.service.ai_service import get_ai_service, ChatError, EmptyResponseError


router = APIRouter(prefix="/v1")


def create_error_response(message: str, code: str = "internal_error", status_code: int = 500) -> Dict:
    """Create standardized error response"""
    return {
        "error": {
            "message": message,
            "type": code,
            "code": status_code,
        }
    }


def create_openai_response(
    content: str,
    model: str,
    usage: Dict[str, int] = None,
    finish_reason: str = "stop"
) -> Dict[str, Any]:
    """Create OpenAI-compatible response"""
    response_id = f"chatcmpl-{uuid.uuid4().hex[:24]}"
    
    return {
        "id": response_id,
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content,
                },
                "finish_reason": finish_reason,
            }
        ],
        "usage": usage or {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        },
    }


def create_streaming_chunk(
    content: str,
    model: str,
    is_first: bool = False,
    is_last: bool = False
) -> str:
    """Create SSE streaming chunk"""
    response_id = f"chatcmpl-{uuid.uuid4().hex[:24]}"
    
    if is_first:
        data = {
            "id": response_id,
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "delta": {"role": "assistant"},
                    "finish_reason": None,
                }
            ],
        }
    elif is_last:
        data = {
            "id": response_id,
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "delta": {},
                    "finish_reason": "stop",
                }
            ],
        }
    else:
        data = {
            "id": response_id,
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "delta": {"content": content},
                    "finish_reason": None,
                }
            ],
        }
    
    return f"data: {json.dumps(data)}\n\n"


@router.get("/models")
async def list_models():
    """
    List available AI models
    
    Returns OpenAI-compatible model list
    """
    try:
        provider_service = get_provider_service()
        models = await provider_service.get_all_models(include_deprecated=False)
        
        return {
            "object": "list",
            "data": [
                model.to_openai_format()
                for model in models.values()
            ],
        }
    
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=create_error_response(str(e), "internal_error")
        )


@router.get("/models/{model_id:path}")
async def get_model(model_id: str):
    """
    Get specific model information
    
    Args:
        model_id: Model ID (supports provider/model format)
    """
    try:
        provider_service = get_provider_service()
        model = await provider_service.get_model(model_id)
        
        if not model:
            raise HTTPException(
                status_code=404,
                detail=create_error_response(
                    f"Model '{model_id}' not found",
                    "model_not_found",
                    404
                )
            )
        
        return model.to_openai_format()
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=create_error_response(str(e), "internal_error")
        )


@router.post("/chat/completions")
async def chat_completions(request: Request):
    """
    Create chat completion
    
    Supports streaming and non-streaming responses.
    Compatible with OpenAI Chat Completions API.
    """
    try:
        # Parse request body
        body = await request.json()
        
        # Validate with DTO
        dto = OpenAIChatRequestDto(body)
        validation = dto.validate()
        
        if not validation.is_valid:
            errors = validation.errors
            raise HTTPException(
                status_code=400,
                detail=create_error_response(
                    f"Validation failed: {errors[0]['message']}",
                    "validation_error",
                    400
                )
            )
        
        # Get AI service
        ai_service = get_ai_service()
        
        if dto.stream:
            # Streaming response
            async def stream_generator():
                try:
                    first_chunk = True
                    full_content = []
                    
                    async for chunk in ai_service.stream_chat(
                        message=dto.get_last_user_message() or "",
                        model=dto.model,
                        temperature=dto.temperature,
                        max_tokens=dto.max_completion_tokens or dto.max_tokens,
                        top_p=dto.top_p,
                    ):
                        # Parse chunk
                        choices = chunk.get("choices", [])
                        if choices:
                            delta = choices[0].get("delta", {})
                            content = delta.get("content", "")
                            
                            if content:
                                if first_chunk:
                                    yield create_streaming_chunk(
                                        "",
                                        dto.model,
                                        is_first=True
                                    )
                                    first_chunk = False
                                
                                yield create_streaming_chunk(
                                    content,
                                    dto.model
                                )
                                full_content.append(content)
                    
                    # Send final chunk
                    yield create_streaming_chunk(
                        "",
                        dto.model,
                        is_last=True
                    )
                    yield "data: [DONE]\n\n"
                
                except Exception as e:
                    error_data = {
                        "error": {
                            "message": str(e),
                            "type": "stream_error",
                        }
                    }
                    yield f"data: {json.dumps(error_data)}\n\n"
            
            return StreamingResponse(
                stream_generator(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "Content-Type": "text/event-stream",
                }
            )
        
        else:
            # Non-streaming response
            result = await ai_service.chat(
                message=dto.get_last_user_message() or "",
                system_prompt=dto.get_system_prompt(),
                model=dto.model,
                temperature=dto.temperature,
                max_tokens=dto.max_completion_tokens or dto.max_tokens,
                top_p=dto.top_p,
            )
            
            response_text = result["response"].get("text", "")
            
            # Estimate token usage
            prompt_tokens = len(dto.messages) * 4  # Rough estimate
            completion_tokens = len(response_text) // 4  # Rough estimate
            
            return create_openai_response(
                content=response_text,
                model=dto.model,
                usage={
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                }
            )
    
    except HTTPException:
        raise
    except EmptyResponseError as e:
        raise HTTPException(
            status_code=502,
            detail=create_error_response(
                f"Provider returned empty response: {str(e)}",
                "empty_response",
                502
            )
        )
    except ModelNotFoundError as e:
        raise HTTPException(
            status_code=404,
            detail=create_error_response(
                str(e),
                "model_not_found",
                404
            )
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=create_error_response(
                f"Internal error: {str(e)}",
                "internal_error",
                500
            )
        )


# Legacy endpoints for compatibility

@router.post("/completions")
async def completions(request: Request):
    """
    Legacy completions endpoint (redirects to chat/completions)
    """
    raise HTTPException(
        status_code=400,
        detail=create_error_response(
            "Legacy completions endpoint not supported. Use /v1/chat/completions instead.",
            "not_supported",
            400
        )
    )


@router.post("/embeddings")
async def embeddings(request: Request):
    """
    Embeddings endpoint (placeholder)
    """
    raise HTTPException(
        status_code=501,
        detail=create_error_response(
            "Embeddings endpoint not yet implemented.",
            "not_implemented",
            501
        )
    )
