"""Admin controller: API key management, model refresh, system info."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..domain.value_objects import RateLimit
from ..dto.admin import (
    ApiKeyListResponse,
    ApiKeyResponse,
    CreateApiKeyRequest,
    CreateApiKeyResponse,
)
from ..middleware.auth import require_admin
from ..providers.factory import create_model_registry, create_provider_chain
from ..services.auth_service import get_auth_service
from ..utils.response import action_response, created, listed, ok

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/ready")
async def ready() -> dict:
    registry = create_model_registry()
    try:
        models = await registry.refresh()
        return {"status": "ready", "models_count": len(registry.get_active())}
    except Exception as exc:
        return {"status": "not_ready", "error": str(exc)}


@router.post("/models/refresh")
async def refresh_models(_=Depends(require_admin)) -> dict:
    registry = create_model_registry()
    all_models = await registry.refresh(force=True)
    active = registry.get_active()
    free = registry.get_free()
    return ok({
        "total_models": len(all_models),
        "active_models": len(active),
        "free_models": len(free),
    })


@router.get("/models")
async def list_all_models(_=Depends(require_admin)) -> dict:
    registry = create_model_registry()
    await registry.refresh()
    all_models = registry.get_all()
    return ok({
        "total": len(all_models),
        "models": {
            full_id: {
                "name": m.name,
                "provider_id": m.provider_id,
                "status": m.status.value,
                "is_free": m.is_free,
                "context_length": m.context_length,
                "capabilities": m.capabilities,
                "cost": {
                    "input": m.input_cost_per_token,
                    "output": m.output_cost_per_token,
                },
            }
            for full_id, m in all_models.items()
        },
    })


@router.get("/providers")
async def list_providers(_=Depends(require_admin)) -> dict:
    chain = create_provider_chain()
    return ok(chain._topology.summary())


@router.post("/keys")
async def create_api_key(
    body: CreateApiKeyRequest,
    _=Depends(require_admin),
) -> dict:
    auth_service = get_auth_service()
    rate_limit = None
    if any([body.requests_per_minute, body.tokens_per_minute, body.requests_per_day]):
        from ..config import get_settings
        settings = get_settings()
        rate_limit = RateLimit(
            requests_per_minute=body.requests_per_minute or settings.auth.default_rpm,
            tokens_per_minute=body.tokens_per_minute or settings.auth.default_tpm,
            requests_per_day=body.requests_per_day or settings.auth.default_rpd,
        )

    raw_key, key = await auth_service.create_key(
        name=body.name,
        owner_id=body.owner_id,
        owner_email=body.owner_email,
        rate_limit=rate_limit,
        permissions=body.permissions,
    )

    return created(CreateApiKeyResponse(
        key=raw_key,
        id=key.id,
        prefix=key.prefix,
        name=key.name,
        createdAt=key.created_at.isoformat(),
    ).model_dump(by_alias=True))


@router.get("/keys")
async def list_api_keys(_=Depends(require_admin)) -> dict:
    auth_service = get_auth_service()
    keys = await auth_service.list_keys()
    return listed(
        [
            ApiKeyResponse(
                id=k.id,
                prefix=k.prefix,
                name=k.name,
                ownerId=k.owner_id,
                status=k.status,
                createdAt=k.created_at.isoformat(),
                lastUsedAt=k.last_used_at.isoformat() if k.last_used_at else None,
                totalRequests=k.total_requests,
                totalTokens=k.total_tokens,
            ).model_dump(by_alias=True)
            for k in keys
        ],
        {"total": len(keys)},
    )


@router.get("/keys/{key_id}")
async def get_api_key(key_id: str, _=Depends(require_admin)) -> dict:
    auth_service = get_auth_service()
    key = await auth_service.get_key(key_id)
    return ok(ApiKeyResponse(
        id=key.id,
        prefix=key.prefix,
        name=key.name,
        ownerId=key.owner_id,
        status=key.status,
        createdAt=key.created_at.isoformat(),
        lastUsedAt=key.last_used_at.isoformat() if key.last_used_at else None,
        totalRequests=key.total_requests,
        totalTokens=key.total_tokens,
    ).model_dump(by_alias=True))


@router.delete("/keys/{key_id}")
async def revoke_api_key(key_id: str, _=Depends(require_admin)) -> dict:
    auth_service = get_auth_service()
    await auth_service.revoke_key(key_id)
    return action_response("revoked", key_id)
