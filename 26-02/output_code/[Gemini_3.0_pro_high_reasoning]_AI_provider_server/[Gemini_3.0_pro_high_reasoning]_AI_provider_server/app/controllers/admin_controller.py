from fastapi import APIRouter, HTTPException, Body
from typing import List, Dict, Any
from app.models.domain import ProviderConfig
from app.services.provider_registry import registry

router = APIRouter()

@router.post("/providers")
async def register_provider(config: ProviderConfig):
    try:
        registry.register_provider(config)
        return {"status": "success", "message": f"Provider {config.provider_id} registered"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/providers")
async def list_providers():
    return [{"id": p.provider_id, "config": p.config} for p in registry.list_providers()]
