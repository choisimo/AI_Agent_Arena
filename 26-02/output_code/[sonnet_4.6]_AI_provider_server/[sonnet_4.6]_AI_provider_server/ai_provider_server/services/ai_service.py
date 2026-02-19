"""
AI Service: core business logic for AI interactions.
- Session-based chat via OpenCode
- Direct chat via provider chain (OpenAI-compatible)
- System prompt injection
- Response text extraction
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from ..config import get_settings
from ..domain.exceptions import EmptyResponseError
from ..domain.value_objects import ModelRef, TokenUsage
from ..providers.chain import ProviderChain
from ..providers.factory import create_provider_chain
from ..providers.opencode import OpenCodeProvider
from .session_service import SessionResolution, SessionService, get_session_service

logger = logging.getLogger(__name__)


@dataclass
class ChatResult:
    session_id: str
    session_created: bool
    original_session_id: str | None
    message_id: str | None
    response_text: str
    system_prompt_injected: bool
    provider_id: str
    usage: TokenUsage = field(default_factory=TokenUsage)
    attempts: list[dict[str, Any]] = field(default_factory=list)
    timestamp: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "sessionId": self.session_id,
            "sessionCreated": self.session_created,
            "originalSessionId": self.original_session_id,
            "messageId": self.message_id,
            "response": {"text": self.response_text},
            "systemPromptInjected": self.system_prompt_injected,
            "_meta": {
                "provider": self.provider_id,
                "timestamp": self.timestamp,
                "attempts": self.attempts if self.attempts else None,
                "usage": {
                    "prompt_tokens": self.usage.prompt_tokens,
                    "completion_tokens": self.usage.completion_tokens,
                    "total_tokens": self.usage.total_tokens,
                },
            },
        }


class AIService:
    """
    Orchestrates AI interactions:
    1. Resolves session (via SessionService)
    2. Injects system prompt for new sessions
    3. Sends message via OpenCode provider (session-based)
    4. Extracts and validates response text
    """

    def __init__(
        self,
        opencode: OpenCodeProvider,
        session_service: SessionService,
    ) -> None:
        self._opencode = opencode
        self._session_service = session_service

    async def chat(
        self,
        message: str,
        session_id: str | None = None,
        title: str = "Auto Session",
        system_prompt: str | None = None,
        model: ModelRef | None = None,
        create_session_if_invalid: bool = True,
    ) -> ChatResult:
        from datetime import datetime, timezone
        timestamp = datetime.now(timezone.utc).isoformat()

        logger.debug(f"AIService.chat: message={message[:50]!r}, session_id={session_id}")

        # 1. Resolve session
        resolution: SessionResolution = await self._session_service.resolve(
            session_id=session_id,
            title=title,
            create_if_invalid=create_session_if_invalid,
        )
        resolved_id = resolution.session_id
        is_new = resolution.is_new

        # 2. Inject system prompt for new sessions
        effective_prompt = system_prompt or get_settings().system_prompt
        injected = False
        if is_new and effective_prompt:
            injected = await self._inject_system_prompt(resolved_id, effective_prompt)

        # 3. Send message
        response = await self._opencode.prompt(resolved_id, message, no_reply=False)

        # 4. Extract text
        text = self._opencode.extract_text(response)
        if not text or not text.strip():
            raise EmptyResponseError(
                "AI provider returned empty response",
                details={"session_id": resolved_id, "response_keys": list(response.keys())},
            )

        logger.info(f"AIService.chat: response={len(text)} chars via OpenCode")

        return ChatResult(
            session_id=resolved_id,
            session_created=is_new,
            original_session_id=resolution.original_session_id,
            message_id=response.get("info", {}).get("id"),
            response_text=text,
            system_prompt_injected=injected,
            provider_id="opencode",
            timestamp=timestamp,
        )

    async def prompt_session(
        self,
        session_id: str,
        message: str,
        no_reply: bool = False,
    ) -> dict[str, Any]:
        """Low-level: send prompt to a specific session."""
        response = await self._opencode.prompt(session_id, message, no_reply=no_reply)
        if not no_reply:
            text = self._opencode.extract_text(response)
            if not text or not text.strip():
                raise EmptyResponseError("AI provider returned empty response")
        return response

    async def _inject_system_prompt(self, session_id: str, prompt: str) -> bool:
        try:
            await self._opencode.prompt(session_id, prompt, no_reply=True)
            logger.debug(f"System prompt injected into session {session_id}")
            return True
        except Exception as exc:
            logger.warning(f"System prompt injection failed: {exc}")
            return False


@lru_cache(maxsize=1)
def get_ai_service() -> AIService:
    from ..config import get_settings
    from ..domain.enums import AuthMethod, ProviderType
    from ..domain.value_objects import ProviderCredential
    from ..providers.opencode import OpenCodeProvider
    settings = get_settings()
    cred = ProviderCredential(
        provider_type=ProviderType.OPENCODE,
        auth_method=AuthMethod.NO_AUTH,
        base_url=settings.opencode.base_url,
    )
    opencode = OpenCodeProvider(cred)
    return AIService(opencode=opencode, session_service=get_session_service())
