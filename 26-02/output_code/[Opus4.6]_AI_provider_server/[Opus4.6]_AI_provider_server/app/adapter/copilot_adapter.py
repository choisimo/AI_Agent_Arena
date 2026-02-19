from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from typing import Any

from app.adapter.base import BaseProviderAdapter
from app.adapter.http_client import get_http_client_manager
from app.config import get_settings
from app.domain.enums import AuthType

logger = logging.getLogger(__name__)


class CopilotAdapter(BaseProviderAdapter):
    """Adapter for GitHub Copilot provider.

    Supports multiple authentication methods:
    - device_code: GitHub device code flow
    - web_auth: Browser-based OAuth
    - api_key: Direct token

    This is a stub adapter; full implementation requires
    the GitHub Copilot API endpoints and OAuth flow.
    """

    @property
    def provider_id(self) -> str:
        return "github-copilot"

    async def chat_completion(
        self,
        model: str,
        messages: list[dict[str, Any]],
        stream: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any] | AsyncGenerator[str, None]:
        settings = get_settings()
        if not settings.copilot.enabled:
            raise RuntimeError("GitHub Copilot provider is not enabled")
        if not settings.copilot.token:
            raise RuntimeError(
                f"GitHub Copilot requires authentication (type: {settings.copilot.auth_type}). "
                "Set COPILOT_TOKEN or complete device code flow."
            )
        # Placeholder: actual implementation would call Copilot API
        raise NotImplementedError(
            "GitHub Copilot direct API integration is not yet implemented. "
            "Use the OpenCode adapter with Copilot configured as a provider in noaicode-serve."
        )

    async def list_models(self) -> list[dict[str, Any]]:
        return [
            {"id": "github-copilot/gpt-4.1", "name": "GPT-4.1 via Copilot"},
            {"id": "github-copilot/gpt-4o", "name": "GPT-4o via Copilot"},
            {"id": "github-copilot/gpt-5-mini", "name": "GPT-5 Mini via Copilot"},
        ]

    async def health_check(self) -> dict[str, Any]:
        settings = get_settings()
        return {
            "status": "ok" if settings.copilot.token else "auth_required",
            "auth_type": settings.copilot.auth_type,
            "enabled": settings.copilot.enabled,
        }

    async def close(self) -> None:
        await get_http_client_manager().close_client("copilot")

    def can_retry_error(self, error: Exception) -> bool:
        return False

    # ---- Device Code Flow (stub) ----

    async def initiate_device_code_flow(self) -> dict[str, str]:
        """Initiate GitHub device code authentication flow.

        Returns a dict with:
        - device_code: The device code
        - user_code: Code to display to user
        - verification_uri: URL for user to visit
        - expires_in: Seconds until expiry
        """
        raise NotImplementedError("Device code flow not yet implemented")

    async def poll_device_code(self, device_code: str) -> dict[str, Any]:
        """Poll for device code completion."""
        raise NotImplementedError("Device code polling not yet implemented")
