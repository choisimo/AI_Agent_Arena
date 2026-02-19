from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.middleware.auth import require_admin
from app.services.api_key_service import ApiKeyService


router = APIRouter()


class CreateApiKeyRequest(BaseModel):
    name: str
    owner_id: str
    owner_email: str | None = None


@router.get("/api-keys")
async def list_api_keys(
    _: None = Depends(require_admin),
    svc: ApiKeyService = Depends(),
):
    keys = svc.list_keys()
    return {
        "data": [
            {
                "id": k.id,
                "prefix": k.prefix,
                "name": k.name,
                "status": k.status,
                "owner": k.owner.model_dump(),
                "created_at": k.created_at.isoformat(),
                "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
                "expires_at": k.expires_at.isoformat() if k.expires_at else None,
            }
            for k in keys
        ]
    }


@router.post("/api-keys")
async def create_api_key(
    body: CreateApiKeyRequest,
    _: None = Depends(require_admin),
    svc: ApiKeyService = Depends(),
):
    created = svc.create_key(body.name, body.owner_id, owner_email=body.owner_email)
    return {
        "data": {
            "id": created.id,
            "key": created.key,
            "prefix": created.prefix,
            "name": created.name,
            "created_at": created.created_at.isoformat(),
        }
    }


@router.post("/api-keys/{key_id}/revoke")
async def revoke_api_key(
    key_id: str,
    _: None = Depends(require_admin),
    svc: ApiKeyService = Depends(),
):
    svc.revoke_key(key_id)
    return {"data": {"success": True, "key_id": key_id}}
