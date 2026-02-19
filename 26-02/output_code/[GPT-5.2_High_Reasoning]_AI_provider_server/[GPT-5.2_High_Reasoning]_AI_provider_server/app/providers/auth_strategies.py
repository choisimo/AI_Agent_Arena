from __future__ import annotations

import time
from dataclasses import dataclass

from app.utils.errors import AuthError


class AuthStrategy:
    async def get_auth_headers(self) -> dict[str, str]:
        raise NotImplementedError


@dataclass
class ApiKeyAuthStrategy(AuthStrategy):
    api_key: str
    header_name: str = "Authorization"
    scheme: str = "Bearer"

    async def get_auth_headers(self) -> dict[str, str]:
        if not self.api_key:
            raise AuthError("Upstream API key is missing")
        if self.header_name.lower() == "authorization":
            return {"Authorization": f"{self.scheme} {self.api_key}"}
        return {self.header_name: self.api_key}


@dataclass
class BearerTokenAuthStrategy(AuthStrategy):
    token: str

    async def get_auth_headers(self) -> dict[str, str]:
        if not self.token:
            raise AuthError("Upstream bearer token is missing")
        return {"Authorization": f"Bearer {self.token}"}


@dataclass
class DeviceCodePendingAuth(AuthError):
    verification_uri: str | None = None
    user_code: str | None = None
    device_code: str | None = None
    expires_in: int | None = None
    interval: int | None = None


@dataclass
class DeviceCodeToken:
    access_token: str
    token_type: str = "Bearer"
    expires_at: float | None = None

    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return time.time() >= self.expires_at
