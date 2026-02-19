"""OpenAI-compatible API controller (/v1/*)."""
from __future__ import annotations

import logging
import time
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ..dto.openai import (
    OpenAIChatRequest,
    OpenAIChatResponse,
    OpenAIModelResponse,
    OpenAIModelsResponse,
    OpenAIResponsesRequest,
    OpenAIResponsesResponse,
)
from ..middleware.auth import require_api_key
from ..providers.factory import create_model_registry, create_provider_chain
from ..services.ai_service import get_ai_service
from ..services.provider_resolver import get_provider_resolver
from ..services.rate_limit_service import get_rate_limit_service
from ..services.session_service import get_session_service
from ..utils.response import ok
from ..utils.sse_writer import SSEWriter
from ..utils.token_counter import estimate_messages_tokens, estimate_tokens

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1", tags=["OpenAI Compatible"])


@router.get("/models")
async def list_models(api_key=Depends(require_api_key)) -> dict:
    registry = create_model_registry()
    await registry.refresh()
    active = registry.get_active()

    chain = create_provider_chain()
    available_providers = {p.provider_id for p in chain._topology.get_available()}

    models = []
    seen_ids: set[str] = set()
    for full_id, info in active.items():
        if "/" not in full_id:
            continue
        if info.provider_id not in available_providers:
            continue
        if full_id in seen_ids:
            continue
        seen_ids.add(full_id)
        models.append(
            OpenAIModelResponse(
                id=full_id,
                owned_by=info.provider_id,
                root=info.id,
            ).model_dump()
        )

    return {"object": "list", "data": models}


@router.get("/models/{model_id:path}")
async def get_model(model_id: str, api_key=Depends(require_api_key)) -> dict:
    registry = create_model_registry()
    await registry.refresh()
    info = registry.get(model_id)
    if not info:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found")
    return OpenAIModelResponse(
        id=f"{info.provider_id}/{info.id}",
        owned_by=info.provider_id,
        root=info.id,
    ).model_dump()


@router.post("/chat/completions")
async def chat_completions(
    request: Request,
    body: OpenAIChatRequest,
    api_key=Depends(require_api_key),
) -> Any:
    rate_limiter = get_rate_limit_service()
    rate_limiter.check(api_key)

    resolver = get_provider_resolver()
    model_ref = await resolver.resolve(body.model)

    session_service = get_session_service()
    session_id = (
        request.headers.get("x-session-id")
        or request.query_params.get("sessionId")
    )
    resolution = await session_service.resolve(
        session_id=session_id,
        title="OpenAI API Session",
        create_if_invalid=True,
    )

    ai_service = get_ai_service()
    prompt_tokens = estimate_messages_tokens(body.to_messages_list())

    user_message = body.extract_user_message()
    system_prompt = body.extract_system_prompt()

    if body.is_streaming():
        completion_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"

        async def _generate():
            try:
                result = await ai_service.chat(
                    message=user_message,
                    session_id=resolution.session_id,
                    title="OpenAI API Session",
                    system_prompt=system_prompt,
                    create_session_if_invalid=False,
                )
                text = result.response_text
                async for chunk in SSEWriter.stream_text(text, body.model, completion_id=completion_id):
                    yield chunk
            except Exception as exc:
                logger.error(f"Streaming error: {exc}")
                yield SSEWriter.event("error", {"error": str(exc)})

        return StreamingResponse(
            _generate(),
            media_type="text/event-stream",
            headers=SSEWriter.setup_sse_headers(),
        )

    result = await ai_service.chat(
        message=user_message,
        session_id=resolution.session_id,
        title="OpenAI API Session",
        system_prompt=system_prompt,
        create_session_if_invalid=False,
    )

    completion_tokens = estimate_tokens(result.response_text)
    response = OpenAIChatResponse.from_text(
        text=result.response_text,
        model=body.model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )
    return JSONResponse(response.model_dump())


@router.post("/responses")
async def responses(
    request: Request,
    body: OpenAIResponsesRequest,
    api_key=Depends(require_api_key),
) -> Any:
    rate_limiter = get_rate_limit_service()
    rate_limiter.check(api_key)

    resolver = get_provider_resolver()
    model_ref = await resolver.resolve(body.model)

    session_service = get_session_service()
    session_id = (
        request.headers.get("x-session-id")
        or request.query_params.get("sessionId")
    )
    resolution = await session_service.resolve(
        session_id=session_id,
        title="OpenAI Responses API Session",
        create_if_invalid=True,
    )

    ai_service = get_ai_service()
    user_message = body.extract_user_message()
    input_tokens = estimate_tokens(user_message)

    if body.is_streaming():
        resp_id = f"resp-{uuid.uuid4().hex[:12]}"

        async def _generate():
            yield SSEWriter.event("response.created", {
                "response": {"id": resp_id, "status": "in_progress", "model": body.model}
            })
            yield SSEWriter.event("response.output_item.added", {
                "output_index": 0,
                "item": {"type": "message", "role": "assistant", "content": []}
            })
            yield SSEWriter.event("response.content_part.added", {
                "output_index": 0, "content_index": 0,
                "part": {"type": "output_text", "text": ""}
            })
            try:
                result = await ai_service.chat(
                    message=user_message,
                    session_id=resolution.session_id,
                    title="OpenAI Responses API Session",
                    create_session_if_invalid=False,
                )
                text = result.response_text
                chunk_size = 20
                for i in range(0, len(text), chunk_size):
                    yield SSEWriter.event("response.output_text.delta", {
                        "output_index": 0, "content_index": 0,
                        "delta": text[i:i + chunk_size]
                    })
                    import asyncio
                    await asyncio.sleep(0)

                output_tokens = estimate_tokens(text)
                yield SSEWriter.event("response.output_text.done", {
                    "output_index": 0, "content_index": 0, "text": text
                })
                yield SSEWriter.event("response.completed", {
                    "response": {
                        "id": resp_id, "status": "completed", "model": body.model,
                        "usage": {
                            "input_tokens": input_tokens,
                            "output_tokens": output_tokens,
                            "total_tokens": input_tokens + output_tokens,
                        }
                    }
                })
                yield SSEWriter.done()
            except Exception as exc:
                logger.error(f"Responses streaming error: {exc}")
                yield SSEWriter.event("error", {"error": str(exc)})

        return StreamingResponse(
            _generate(),
            media_type="text/event-stream",
            headers=SSEWriter.setup_sse_headers(),
        )

    result = await ai_service.chat(
        message=user_message,
        session_id=resolution.session_id,
        title="OpenAI Responses API Session",
        create_session_if_invalid=False,
    )
    output_tokens = estimate_tokens(result.response_text)
    response = OpenAIResponsesResponse.from_text(
        text=result.response_text,
        model=body.model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
    return JSONResponse(response.model_dump())
