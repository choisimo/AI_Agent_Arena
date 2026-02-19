from __future__ import annotations

from dataclasses import dataclass

from app.providers.auth_strategies import AuthStrategy
from app.repositories.token_repository import TokenRepository
from app.utils.errors import AuthError


@dataclass
class TokenStoreBearerAuthStrategy(AuthStrategy):
    provider_id: str
    token_repo: TokenRepository

    async def get_auth_headers(self) -> dict[str, str]:
        token = self.token_repo.get(self.provider_id)
        if token is None:
            raise AuthError(
                f"No stored token for provider '{self.provider_id}'. Complete device-code auth via /admin/providers/{self.provider_id}/device-code/*"
            )
        return {"Authorization": f"{token.token_type} {token.access_token}"}
