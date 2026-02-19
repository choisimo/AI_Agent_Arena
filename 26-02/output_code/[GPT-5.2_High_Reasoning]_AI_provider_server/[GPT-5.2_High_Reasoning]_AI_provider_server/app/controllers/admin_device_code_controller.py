from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.middleware.auth import require_admin
from app.repositories.provider_config_repository import ProviderConfigRepository
from app.services.device_code_auth_service import DeviceCodeAuthService
from app.utils.errors import ConfigError


router = APIRouter()


class DeviceCodePollRequest(BaseModel):
    device_code: str


@router.post("/providers/{provider_id}/device-code/start")
async def start_device_code(
    provider_id: str,
    _: None = Depends(require_admin),
    cfg_repo: ProviderConfigRepository = Depends(),
    svc: DeviceCodeAuthService = Depends(),
):
    cfg = cfg_repo.load()
    provider = next((p for p in cfg.providers if p.id == provider_id and p.enabled), None)
    if provider is None:
        raise ConfigError(f"Provider not found or disabled: {provider_id}")

    result = await svc.start(provider)
    return {
        "data": {
            "provider_id": provider_id,
            "verification_uri": result.verification_uri,
            "user_code": result.user_code,
            "device_code": result.device_code,
            "expires_in": result.expires_in,
            "interval": result.interval,
        }
    }


@router.post("/providers/{provider_id}/device-code/poll")
async def poll_device_code(
    provider_id: str,
    body: DeviceCodePollRequest,
    _: None = Depends(require_admin),
    cfg_repo: ProviderConfigRepository = Depends(),
    svc: DeviceCodeAuthService = Depends(),
):
    cfg = cfg_repo.load()
    provider = next((p for p in cfg.providers if p.id == provider_id and p.enabled), None)
    if provider is None:
        raise ConfigError(f"Provider not found or disabled: {provider_id}")

    token = await svc.poll_and_store(provider, device_code=body.device_code)
    return {
        "data": {
            "provider_id": provider_id,
            "token_type": token.token_type,
            "expires_at": token.expires_at,
        }
    }
