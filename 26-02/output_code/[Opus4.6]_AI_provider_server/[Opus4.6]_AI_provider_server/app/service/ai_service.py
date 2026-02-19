from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.adapter.opencode_adapter import get_opencode_adapter
from app.config import get_settings
from app.domain.exceptions import EmptyResponseError
from app.domain.models import ChatResult
from app.service.model_service import get_model_service
from app.service.provider_service import get_provider_service
from app.service.session_service import get_session_service

logger = logging.getLogger(__name__)


class AIService:
    """Core business logic for AI interactions.

    Orchestrates session management, system prompt injection,
    model resolution, and provider chain execution.
    """

    def __init__(self) -> None:
        self._adapter = get_opencode_adapter()
        self._session_service = get_session_service()
        self._provider_service = get_provider_service()
        self._model_service = get_model_service()

    async def chat(
        self,
        message: str,
        session_id: str | None = None,
        title: str = "Auto Session",
        system_prompt: str | None = None,
        model: str | None = None,
        provider: str | None = None,
        create_session_if_invalid: bool = True,
    ) -> ChatResult:
        settings = get_settings()
        request_time = datetime.now(timezone.utc).isoformat()

        # 1. Resolve session
        session_result = await self._session_service.resolve_session(
            session_id=session_id,
            title=title,
            create_if_invalid=create_session_if_invalid,
        )
        resolved_session_id = session_result.session_id
        is_new = session_result.is_new

        # 2. Inject system prompt for new sessions
        system_prompt_injected = False
        effective_prompt = system_prompt or settings.system_prompt
        if is_new and effective_prompt:
            system_prompt_injected = await self._inject_system_prompt(
                resolved_session_id, effective_prompt
            )

        # 3. Resolve model if specified
        resolved_model = None
        if model:
            resolved_model = await self._model_service.resolve_model(model)

        # 4. Send message through provider chain
        result = await self._provider_service.execute_with_fallback(
            session_id=resolved_session_id,
            message=message,
        )

        response = result["response"]
        provider_name = result["provider"]

        # 5. Extract and validate response text
        response_text = self._extract_response_text(response)
        if not response_text or not response_text.strip():
            raise EmptyResponseError(
                "AI provider returned empty response",
                {"provider": provider_name},
            )

        return ChatResult(
            session_id=resolved_session_id,
            session_created=is_new,
            response_text=response_text,
            message_id=self._extract_message_id(response),
            provider_name=provider_name,
            system_prompt_injected=system_prompt_injected,
            original_session_id=session_result.original_session_id,
            metadata={
                "provider": provider_name,
                "timestamp": request_time,
                "model": resolved_model,
            },
        )

    async def prompt(
        self,
        session_id: str,
        message: str,
        no_reply: bool = False,
    ) -> dict[str, Any]:
        result = await self._provider_service.execute_with_fallback(
            session_id=session_id,
            message=message,
            no_reply=no_reply,
        )
        response = result["response"]

        if not no_reply:
            text = self._extract_response_text(response)
            if not text or not text.strip():
                raise EmptyResponseError("AI provider returned empty response")

        return response

    async def _inject_system_prompt(self, session_id: str, prompt: str) -> bool:
        try:
            await self._adapter.prompt(session_id, prompt, no_reply=True)
            logger.info("System prompt injected into session %s", session_id)
            return True
        except Exception as e:
            logger.error("System prompt injection failed: %s", e)
            return False

    @staticmethod
    def _extract_response_text(response: Any) -> str:
        if not response or not isinstance(response, dict):
            return ""

        # Method 1: Direct parts array
        parts = response.get("parts")
        if isinstance(parts, list):
            text = "".join(p.get("text", "") for p in parts if p.get("type") == "text")
            if text:
                return text

        # Method 2: Nested in info.assistant.parts
        info = response.get("info", {})
        if isinstance(info, dict):
            assistant = info.get("assistant", {})
            if isinstance(assistant, dict):
                a_parts = assistant.get("parts")
                if isinstance(a_parts, list):
                    text = "".join(p.get("text", "") for p in a_parts if p.get("type") == "text")
                    if text:
                        return text

        # Method 3: Direct text field
        if isinstance(response.get("text"), str):
            return response["text"]

        # Method 4: message.content
        msg = response.get("message", {})
        if isinstance(msg, dict) and isinstance(msg.get("content"), str):
            return msg["content"]

        # Method 5: content field
        if isinstance(response.get("content"), str):
            return response["content"]

        # Method 6: data wrapper (recurse)
        if "data" in response and isinstance(response["data"], dict):
            return AIService._extract_response_text(response["data"])

        return ""

    @staticmethod
    def _extract_message_id(response: Any) -> str | None:
        if isinstance(response, dict):
            info = response.get("info", {})
            if isinstance(info, dict):
                return info.get("id")
        return None


_service_instance: AIService | None = None


def get_ai_service() -> AIService:
    global _service_instance
    if _service_instance is None:
        _service_instance = AIService()
    return _service_instance
