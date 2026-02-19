from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.dto.openai import (
    OpenAIChatRequestDTO,
    OpenAIChatResponseDTO,
    OpenAIModelDTO,
    OpenAIModelsListDTO,
    OpenAIResponsesRequestDTO,
    OpenAIResponsesResponseDTO,
)
from app.middleware.auth import auth_dependency
from app.repository.model_registry import get_model_registry
from app.service.ai_service import get_ai_service
from app.service.model_service import get_model_service
from app.service.session_service import get_session_service
from app.util.streaming import openai_stream_generator, responses_stream_generator
from app.util.token_counter import estimate_messages_tokens, estimate_tokens

router = APIRouter(prefix="/v1", tags=["OpenAI Compatible"])


@router.get("/models")
async def list_models(_auth: Any = Depends(auth_dependency)) -> dict[str, Any]:
    registry = get_model_registry()
    await registry.refresh()
    active_models = registry.get_active()

    data: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for model in active_models.values():
        qualified = model.qualified_id
        if qualified not in seen_ids:
            data.append(model.to_openai_model())
            seen_ids.add(qualified)
        # Also add bare model ID for compatibility
        if model.id not in seen_ids:
            data.append({
                "id": model.id,
                "object": "model",
                "created": model.to_openai_model()["created"],
                "owned_by": model.provider_id,
            })
            seen_ids.add(model.id)

    return {"object": "list", "data": data}


@router.get("/models/{model_id:path}")
async def get_model(model_id: str, _auth: Any = Depends(auth_dependency)) -> dict[str, Any]:
    model_service = get_model_service()
    model_info = await model_service.find_model(model_id)
    if model_info:
        return model_info.to_openai_model()
    # Return generic model info for unknown models
    return OpenAIModelDTO(id=model_id, owned_by="unknown").model_dump()


@router.post("/chat/completions")
async def chat_completions(
    request: OpenAIChatRequestDTO,
    _auth: Any = Depends(auth_dependency),
) -> Any:
    ai_service = get_ai_service()
    model_service = get_model_service()
    session_service = get_session_service()

    resolved_model = await model_service.resolve_model(request.model)

    session_result = await session_service.resolve_session(
        title="OpenAI API Session",
        create_if_invalid=True,
    )

    prompt_tokens = estimate_messages_tokens(
        [m.model_dump() for m in request.messages]
    )

    if request.is_streaming:
        result = await ai_service.chat(
            **request.to_service_params(session_result.session_id),
        )
        generator = openai_stream_generator(
            response_text=result.response_text,
            model=request.model,
            prompt_tokens=prompt_tokens,
            include_usage=request.should_include_usage,
        )
        return StreamingResponse(
            generator,
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
        )

    result = await ai_service.chat(
        **request.to_service_params(session_result.session_id),
    )
    completion_tokens = estimate_tokens(result.response_text)
    return OpenAIChatResponseDTO.from_result(
        response_text=result.response_text,
        model=request.model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    ).model_dump()


@router.post("/responses")
async def responses_api(
    request: OpenAIResponsesRequestDTO,
    _auth: Any = Depends(auth_dependency),
) -> Any:
    ai_service = get_ai_service()
    model_service = get_model_service()
    session_service = get_session_service()

    resolved_model = await model_service.resolve_model(request.model)

    session_result = await session_service.resolve_session(
        title="OpenAI Responses API Session",
        create_if_invalid=True,
    )

    input_text = request.extract_user_message()
    input_tokens = estimate_tokens(input_text)

    if request.is_streaming:
        result = await ai_service.chat(
            **request.to_service_params(session_result.session_id),
        )
        generator = responses_stream_generator(
            response_text=result.response_text,
            model=request.model,
            input_tokens=input_tokens,
        )
        return StreamingResponse(
            generator,
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
        )

    result = await ai_service.chat(
        **request.to_service_params(session_result.session_id),
    )
    output_tokens = estimate_tokens(result.response_text)
    return OpenAIResponsesResponseDTO.from_result(
        response_text=result.response_text,
        model=request.model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    ).model_dump()
