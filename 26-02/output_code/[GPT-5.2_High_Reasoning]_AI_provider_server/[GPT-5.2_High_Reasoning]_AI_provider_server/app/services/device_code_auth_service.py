from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from app.domain.provider_config import ProviderConfig
from app.providers.auth_strategies import DeviceCodePendingAuth, DeviceCodeToken
from app.repositories.token_repository import TokenRepository
from app.services.http_client_service import HttpClientService
from app.utils.errors import ConfigError, UpstreamError


@dataclass(frozen=True)
class DeviceCodeStartResult:
    verification_uri: str
    user_code: str
    device_code: str
    expires_in: int
    interval: int


class DeviceCodeAuthService:
    def __init__(self, http_client: HttpClientService, token_repo: TokenRepository):
        self._http_client = http_client
        self._token_repo = token_repo

    async def start(self, provider: ProviderConfig) -> DeviceCodeStartResult:
        if provider.auth.type != "device_code":
            raise ConfigError(f"Provider '{provider.id}' is not configured for device_code auth")

        if not provider.auth.device_authorization_endpoint or not provider.auth.client_id:
            raise ConfigError(f"Provider '{provider.id}' device_code auth is missing endpoints/client_id")

        client = await self._http_client.get_client()
        payload = {
            "client_id": provider.auth.client_id,
            "scope": " ".join(provider.auth.scopes or []),
        }

        resp = await client.post(provider.auth.device_authorization_endpoint, data=payload)
        if resp.status_code >= 400:
            raise UpstreamError("Device authorization request failed", status_code=resp.status_code, detail=resp.text)

        data: dict[str, Any] = resp.json()
        verification_uri = data.get("verification_uri") or data.get("verification_uri_complete")
        user_code = data.get("user_code")
        device_code = data.get("device_code")
        expires_in = int(data.get("expires_in") or 0)
        interval = int(data.get("interval") or 5)

        if not verification_uri or not user_code or not device_code or expires_in <= 0:
            raise UpstreamError("Device authorization response missing required fields", status_code=502, detail=str(data))

        return DeviceCodeStartResult(
            verification_uri=str(verification_uri),
            user_code=str(user_code),
            device_code=str(device_code),
            expires_in=expires_in,
            interval=interval,
        )

    async def poll_and_store(self, provider: ProviderConfig, device_code: str) -> DeviceCodeToken:
        if provider.auth.type != "device_code":
            raise ConfigError(f"Provider '{provider.id}' is not configured for device_code auth")

        if not provider.auth.token_endpoint or not provider.auth.client_id:
            raise ConfigError(f"Provider '{provider.id}' device_code auth is missing token_endpoint/client_id")

        client = await self._http_client.get_client()
        payload = {
            "client_id": provider.auth.client_id,
            "device_code": device_code,
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        }

        resp = await client.post(provider.auth.token_endpoint, data=payload)
        if resp.status_code >= 400:
            try:
                err = resp.json()
            except Exception:
                err = {"error": resp.text}

            if isinstance(err, dict) and err.get("error") == "authorization_pending":
                raise DeviceCodePendingAuth(
                    "authorization_pending",
                    verification_uri=None,
                    user_code=None,
                    device_code=device_code,
                    expires_in=None,
                    interval=None,
                )

            raise UpstreamError("Device token request failed", status_code=resp.status_code, detail=str(err))

        data: dict[str, Any] = resp.json()
        access_token = data.get("access_token")
        token_type = data.get("token_type") or "Bearer"
        expires_in = data.get("expires_in")

        if not access_token:
            raise UpstreamError("Device token response missing access_token", status_code=502, detail=str(data))

        expires_at = None
        if expires_in is not None:
            try:
                expires_at = time.time() + int(expires_in)
            except Exception:
                expires_at = None

        token = DeviceCodeToken(access_token=str(access_token), token_type=str(token_type), expires_at=expires_at)
        self._token_repo.put(provider.id, token)
        return token
