from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.dto.openai import OpenAIChatCompletionsRequestDto, OpenAIResponsesRequestDto
from app.middleware.auth import require_api_key
from app.services.model_registry_service import ModelRegistryService
from app.services.model_router_service import ModelRouterService
from app.services.provider_manager_service import ProviderManagerService
from app.utils.errors import ModelNotFoundError


router = APIRouter()


@router.get("/models")
async def list_models(
    _: None = Depends(require_api_key),
    registry: ModelRegistryService = Depends(),
    providers: ProviderManagerService = Depends(),
):
    await registry.refresh_from_models_dev(providers.load_configs(), force=False)
    data = [m.to_openai_model() for m in registry.list_models(include_deprecated=False)]
    return {"object": "list", "data": data}


@router.get("/models/{model_id:path}")
async def get_model(
    model_id: str,
    _: None = Depends(require_api_key),
    registry: ModelRegistryService = Depends(),
    providers: ProviderManagerService = Depends(),
):
    await registry.refresh_from_models_dev(providers.load_configs(), force=False)
    m = registry.resolve_model(model_id)
    if m.status == "deprecated":
        raise ModelNotFoundError(f"Model '{model_id}' not found")
    return m.to_openai_model()


@router.post("/chat/completions")
async def chat_completions(
    request: OpenAIChatCompletionsRequestDto,
    _: None = Depends(require_api_key),
    registry: ModelRegistryService = Depends(),
    providers: ProviderManagerService = Depends(),
    router_svc: ModelRouterService = Depends(),
):
    await registry.refresh_from_models_dev(providers.load_configs(), force=False)
    model = await router_svc.resolve(request.model)

    bundle = providers.build_provider(model.provider_id)
    payload: dict[str, Any] = dict(request.model_dump())

    payload["model"] = model.model_id

    stream = bool(request.stream)
    result = await bundle.provider.chat_completions(payload=payload, stream=stream)
    if not stream:
        return result

    return StreamingResponse(
        result,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/responses")
async def responses(
    request: OpenAIResponsesRequestDto,
    _: None = Depends(require_api_key),
    registry: ModelRegistryService = Depends(),
    providers: ProviderManagerService = Depends(),
    router_svc: ModelRouterService = Depends(),
):
    await registry.refresh_from_models_dev(providers.load_configs(), force=False)
    model = await router_svc.resolve(request.model)

    bundle = providers.build_provider(model.provider_id)
    payload: dict[str, Any] = dict(request.model_dump())
    payload["model"] = model.model_id

    stream = bool(request.stream)
    result = await bundle.provider.responses(payload=payload, stream=stream)
    if not stream:
        return result

    return StreamingResponse(
        result,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
