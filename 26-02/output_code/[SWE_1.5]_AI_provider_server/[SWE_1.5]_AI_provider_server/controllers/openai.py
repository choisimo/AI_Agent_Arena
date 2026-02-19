"""
OpenAI Compatible API Controller

Provides OpenAI-compatible endpoints for AI model interactions.
"""

import asyncio
import json
from typing import Any, Dict, List, Optional, Union
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sse_starlette.sse import EventSourceResponse

from dtos.openai import (
    OpenAIChatRequest,
    OpenAIChatResponse,
    OpenAIModelsResponse,
    OpenAIModel,
    OpenAIErrorResponse,
    OpenAIError,
)
from services.provider import ProviderService
from adapters.provider_adapters import ProviderAdapterManager
from utils.dependencies import get_provider_service, get_adapter_manager
from utils.logger import get_logger
from utils.errors import ProviderError, ModelError

logger = get_logger(__name__)

router = APIRouter(prefix="/v1", tags=["openai"])


@router.get("/models", response_model=OpenAIModelsResponse)
async def list_models(
    service: ProviderService = Depends(get_provider_service),
) -> OpenAIModelsResponse:
    """List available models in OpenAI format."""
    try:
        # Get all active models
        models = await service.get_active_models()
        
        # Convert to OpenAI format
        openai_models = []
        for model in models:
            openai_model = OpenAIModel(
                id=f"{model.provider}/{model.id}",
                created=int(model.last_updated.timestamp()),
                owned_by=model.provider,
                root=model.id,
            )
            openai_models.append(openai_model)
        
        return OpenAIModelsResponse(
            object="list",
            data=openai_models,
        )
        
    except Exception as e:
        logger.error(f"Failed to list models: {e}")
        raise HTTPException(status_code=500, detail="Failed to list models")


@router.get("/models/{model_id}")
async def get_model(
    model_id: str,
    service: ProviderService = Depends(get_provider_service),
) -> Dict[str, Any]:
    """Get model information in OpenAI format."""
    try:
        # Parse model_id to extract provider and model name
        if "/" in model_id:
            provider_name, model_name = model_id.split("/", 1)
        else:
            # If no provider specified, try to find the model
            model = await service.get_model(model_id)
            if model:
                provider_name = model.provider
                model_name = model.id
            else:
                raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
        
        # Get model details
        model = await service.get_model(model_name)
        if not model:
            raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
        
        return OpenAIModel(
            id=model_id,
            created=int(model.last_updated.timestamp()),
            owned_by=model.provider,
            root=model.id,
        ).dict()
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get model {model_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to get model")


@router.post("/chat/completions")
async def chat_completions(
    request: OpenAIChatRequest,
    http_request: Request,
    service: ProviderService = Depends(get_provider_service),
    adapter_manager: ProviderAdapterManager = Depends(get_adapter_manager),
) -> Union[Dict[str, Any], StreamingResponse]:
    """Create chat completion in OpenAI format."""
    try:
        # Parse model to extract provider and model name
        model_id = request.model
        if "/" in model_id:
            provider_name, model_name = model_id.split("/", 1)
        else:
            # Find provider for this model
            model = await service.get_model(model_id)
            if not model:
                raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
            provider_name = model.provider
            model_name = model.id
        
        # Get provider adapter
        adapter = adapter_manager.get_adapter(provider_name)
        if not adapter:
            raise HTTPException(status_code=404, detail=f"Provider '{provider_name}' not found")
        
        # Check if model supports chat
        model = await service.get_model(model_name)
        if not model or "chat" not in [c.value for c in model.capabilities]:
            raise HTTPException(status_code=400, detail=f"Model '{model_id}' does not support chat completions")
        
        # Prepare request payload
        payload = _prepare_chat_payload(request, model_name)
        
        # Handle streaming
        if request.stream:
            return StreamingResponse(
                _stream_chat_completion(adapter, payload, model_id),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "Access-Control-Allow-Origin": "*",
                }
            )
        else:
            # Non-streaming response
            response = await _make_chat_request(adapter, payload)
            return _format_chat_response(response, model_id)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat completion failed: {e}")
        raise HTTPException(status_code=500, detail="Chat completion failed")


@router.post("/completions")
async def completions(
    request: Dict[str, Any],
    http_request: Request,
    service: ProviderService = Depends(get_provider_service),
    adapter_manager: ProviderAdapterManager = Depends(get_adapter_manager),
) -> Union[Dict[str, Any], StreamingResponse]:
    """Create completion in OpenAI format."""
    try:
        # Parse model
        model_id = request.get("model", "")
        if "/" in model_id:
            provider_name, model_name = model_id.split("/", 1)
        else:
            model = await service.get_model(model_id)
            if not model:
                raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
            provider_name = model.provider
            model_name = model.id
        
        # Get provider adapter
        adapter = adapter_manager.get_adapter(provider_name)
        if not adapter:
            raise HTTPException(status_code=404, detail=f"Provider '{provider_name}' not found")
        
        # Check if model supports completions
        model = await service.get_model(model_name)
        if not model or "completions" not in [c.value for c in model.capabilities]:
            raise HTTPException(status_code=400, detail=f"Model '{model_id}' does not support completions")
        
        # Prepare request payload
        payload = _prepare_completion_payload(request, model_name)
        
        # Handle streaming
        if request.get("stream", False):
            return StreamingResponse(
                _stream_completion(adapter, payload, model_id),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "Access-Control-Allow-Origin": "*",
                }
            )
        else:
            # Non-streaming response
            response = await _make_completion_request(adapter, payload)
            return _format_completion_response(response, model_id)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Completion failed: {e}")
        raise HTTPException(status_code=500, detail="Completion failed")


@router.post("/embeddings")
async def embeddings(
    request: Dict[str, Any],
    service: ProviderService = Depends(get_provider_service),
    adapter_manager: ProviderAdapterManager = Depends(get_adapter_manager),
) -> Dict[str, Any]:
    """Create embeddings in OpenAI format."""
    try:
        # Parse model
        model_id = request.get("model", "")
        if "/" in model_id:
            provider_name, model_name = model_id.split("/", 1)
        else:
            model = await service.get_model(model_id)
            if not model:
                raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
            provider_name = model.provider
            model_name = model.id
        
        # Get provider adapter
        adapter = adapter_manager.get_adapter(provider_name)
        if not adapter:
            raise HTTPException(status_code=404, detail=f"Provider '{provider_name}' not found")
        
        # Check if model supports embeddings
        model = await service.get_model(model_name)
        if not model or "embeddings" not in [c.value for c in model.capabilities]:
            raise HTTPException(status_code=400, detail=f"Model '{model_id}' does not support embeddings")
        
        # Prepare request payload
        payload = _prepare_embeddings_payload(request, model_name)
        
        # Make request
        response = await _make_embeddings_request(adapter, payload)
        return _format_embeddings_response(response, model_id)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Embeddings failed: {e}")
        raise HTTPException(status_code=500, detail="Embeddings failed")


async def _make_chat_request(adapter, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Make chat completion request."""
    url = f"{adapter.provider.base_url.rstrip('/')}/chat/completions"
    response = await adapter._make_request("POST", url, json=payload)
    return response.json()


async def _stream_chat_completion(adapter, payload: Dict[str, Any], model_id: str):
    """Stream chat completion response."""
    url = f"{adapter.provider.base_url.rstrip('/')}/chat/completions"
    
    async with await adapter.get_client() as client:
        headers = adapter._build_headers()
        
        async with client.stream("POST", url, headers=headers, json=payload) as response:
            response.raise_for_status()
            
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                
                if line.startswith("data: "):
                    data = line[6:]
                    
                    if data == "[DONE]":
                        yield "data: [DONE]\n\n"
                        break
                    
                    try:
                        json_data = json.loads(data)
                        # Add model ID if not present
                        if "model" not in json_data:
                            json_data["model"] = model_id
                        yield f"data: {json.dumps(json_data)}\n\n"
                    except json.JSONDecodeError:
                        continue


def _prepare_chat_payload(request: OpenAIChatRequest, model_name: str) -> Dict[str, Any]:
    """Prepare chat completion payload."""
    payload = {
        "model": model_name,
        "messages": [msg.dict() for msg in request.messages],
        "stream": request.stream,
    }
    
    # Add optional parameters
    if request.temperature is not None:
        payload["temperature"] = request.temperature
    if request.max_tokens is not None:
        payload["max_tokens"] = request.max_tokens
    if request.top_p is not None:
        payload["top_p"] = request.top_p
    if request.frequency_penalty is not None:
        payload["frequency_penalty"] = request.frequency_penalty
    if request.presence_penalty is not None:
        payload["presence_penalty"] = request.presence_penalty
    if request.stop is not None:
        payload["stop"] = request.stop
    
    return payload


def _prepare_completion_payload(request: Dict[str, Any], model_name: str) -> Dict[str, Any]:
    """Prepare completion payload."""
    payload = {
        "model": model_name,
        "prompt": request.get("prompt", ""),
        "stream": request.get("stream", False),
    }
    
    # Add optional parameters
    for param in ["max_tokens", "temperature", "top_p", "frequency_penalty", "presence_penalty", "stop"]:
        if param in request and request[param] is not None:
            payload[param] = request[param]
    
    return payload


def _prepare_embeddings_payload(request: Dict[str, Any], model_name: str) -> Dict[str, Any]:
    """Prepare embeddings payload."""
    payload = {
        "model": model_name,
        "input": request.get("input", ""),
    }
    
    # Add optional parameters
    if "encoding_format" in request:
        payload["encoding_format"] = request["encoding_format"]
    if "dimensions" in request:
        payload["dimensions"] = request["dimensions"]
    if "user" in request:
        payload["user"] = request["user"]
    
    return payload


def _format_chat_response(response: Dict[str, Any], model_id: str) -> Dict[str, Any]:
    """Format chat completion response."""
    # Ensure model ID is included
    if "model" not in response:
        response["model"] = model_id
    
    return response


def _format_completion_response(response: Dict[str, Any], model_id: str) -> Dict[str, Any]:
    """Format completion response."""
    # Ensure model ID is included
    if "model" not in response:
        response["model"] = model_id
    
    return response


def _format_embeddings_response(response: Dict[str, Any], model_id: str) -> Dict[str, Any]:
    """Format embeddings response."""
    # Ensure model ID is included
    if "model" not in response:
        response["model"] = model_id
    
    return response


async def _make_completion_request(adapter, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Make completion request."""
    url = f"{adapter.provider.base_url.rstrip('/')}/completions"
    response = await adapter._make_request("POST", url, json=payload)
    return response.json()


async def _stream_completion(adapter, payload: Dict[str, Any], model_id: str):
    """Stream completion response."""
    url = f"{adapter.provider.base_url.rstrip('/')}/completions"
    
    async with await adapter.get_client() as client:
        headers = adapter._build_headers()
        
        async with client.stream("POST", url, headers=headers, json=payload) as response:
            response.raise_for_status()
            
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                
                if line.startswith("data: "):
                    data = line[6:]
                    
                    if data == "[DONE]":
                        yield "data: [DONE]\n\n"
                        break
                    
                    try:
                        json_data = json.loads(data)
                        # Add model ID if not present
                        if "model" not in json_data:
                            json_data["model"] = model_id
                        yield f"data: {json.dumps(json_data)}\n\n"
                    except json.JSONDecodeError:
                        continue


async def _make_embeddings_request(adapter, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Make embeddings request."""
    url = f"{adapter.provider.base_url.rstrip('/')}/embeddings"
    response = await adapter._make_request("POST", url, json=payload)
    return response.json()


# Error handling
@router.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle HTTP exceptions with OpenAI error format."""
    return Response(
        status_code=exc.status_code,
        content=json.dumps({
            "error": {
                "message": exc.detail,
                "type": "invalid_request_error",
                "code": "invalid_request_error",
            }
        }),
        media_type="application/json",
    )


@router.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle general exceptions with OpenAI error format."""
    logger.error(f"Unhandled exception: {exc}")
    
    return Response(
        status_code=500,
        content=json.dumps({
            "error": {
                "message": "Internal server error",
                "type": "internal_server_error",
                "code": "internal_server_error",
            }
        }),
        media_type="application/json",
    )
