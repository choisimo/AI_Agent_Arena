"""Chat service for handling chat completions."""

from collections.abc import AsyncGenerator
from typing import Any
from uuid import uuid4

import structlog

from app.domain.session import Message, MessageRole, Session
from app.dto.chat import ChatCompletionRequest, ChatCompletionResponse, ChatCompletionChoice, ChatMessage, Usage
from app.providers.base import AuthError, ChatRequest, ChatResponse, ProviderError, RateLimitError
from app.providers.registry import get_provider
from app.repository.session import get_session_repository
from app.service.model_registry import get_model_registry

logger = structlog.get_logger()


class ChatService:
    """Service for chat completion operations."""

    _instance: "ChatService | None" = None

    def __init__(self) -> None:
        self._session_repo = get_session_repository()
        self._model_registry = get_model_registry()

    @classmethod
    def get_instance(cls) -> "ChatService":
        """Get singleton instance."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def complete(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        """Process a chat completion request."""
        # Resolve model
        resolved = self._model_registry.resolve_model_string(request.model)
        if not resolved:
            raise ValueError(f"Model '{request.model}' not found")

        provider_id, model_id = resolved

        # Get provider
        provider = await get_provider(provider_id)

        # Build chat request
        chat_request = self._build_chat_request(request, model_id)

        try:
            # Send request
            response = await provider.chat(chat_request)

            # Convert to DTO
            return self._build_response(response, request.model)

        except AuthError:
            logger.warning("Auth error, trying fallback", provider=provider_id)
            raise
        except RateLimitError as e:
            logger.warning("Rate limit hit", provider=provider_id, retry_after=e.retry_after)
            raise

    async def complete_stream(
        self, request: ChatCompletionRequest
    ) -> AsyncGenerator[str, None]:
        """Process a streaming chat completion request."""
        import json

        # Resolve model
        resolved = self._model_registry.resolve_model_string(request.model)
        if not resolved:
            raise ValueError(f"Model '{request.model}' not found")

        provider_id, model_id = resolved

        # Get provider
        provider = await get_provider(provider_id)

        # Build chat request
        chat_request = self._build_chat_request(request, model_id)
        chat_request.stream = True

        chunk_id = f"chatcmpl-{uuid4().hex[:8]}"

        try:
            async for chunk in provider.chat_stream(chat_request):
                chunk_data = {
                    "id": chunk.id or chunk_id,
                    "object": "chat.completion.chunk",
                    "created": chunk.created,
                    "model": request.model,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"content": chunk.delta} if chunk.delta else {},
                            "finish_reason": chunk.finish_reason,
                        }
                    ],
                }
                yield f"data: {json.dumps(chunk_data)}\n\n"

            yield "data: [DONE]\n\n"

        except Exception as e:
            logger.error("Stream error", error=str(e))
            raise

    async def chat_with_session(
        self,
        session_id: str | None,
        message: str,
        model: str | None = None,
        system_prompt: str | None = None,
    ) -> dict[str, Any]:
        """Chat with automatic session management."""
        # Resolve or create session
        session: Session
        if session_id:
            session = await self._session_repo.get_by_id(session_id)
            if not session:
                session = await self._session_repo.create(title="Chat Session")
        else:
            session = await self._session_repo.create(title="Chat Session")

        # Add system prompt if new session
        if system_prompt and session.message_count == 0:
            session.add_system_message(system_prompt)

        # Add user message
        session.add_user_message(message)

        # Build request
        messages = session.to_openai_messages()
        model_id = model or self._get_default_model()

        request = ChatCompletionRequest(
            model=model_id,
            messages=[ChatMessage(role=m["role"], content=m["content"]) for m in messages],
        )

        # Get completion
        response = await self.complete(request)

        # Extract response text
        response_text = response.choices[0].message.content
        if isinstance(response_text, list):
            response_text = " ".join(p.get("text", "") for p in response_text if p.get("type") == "text")

        # Add assistant message
        session.add_assistant_message(response_text)

        # Save session
        await self._session_repo.save(session)

        return {
            "session_id": session.id,
            "message_id": response.id,
            "response": {"text": response_text},
            "provider": response.choices[0].message.role,
            "model": response.model,
        }

    def _build_chat_request(self, request: ChatCompletionRequest, model_id: str) -> ChatRequest:
        """Build provider chat request from DTO."""
        messages = []
        for msg in request.messages:
            if isinstance(msg.content, str):
                messages.append({"role": msg.role, "content": msg.content})
            elif isinstance(msg.content, list):
                messages.append({"role": msg.role, "content": msg.content})
            else:
                messages.append({"role": msg.role, "content": msg.content})

        return ChatRequest(
            model=model_id,
            messages=messages,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            top_p=request.top_p,
            stop=request.stop,
            stream=request.stream,
            tools=request.tools,
            tool_choice=request.tool_choice,
            user=request.user,
        )

    def _build_response(self, response: ChatResponse, model: str) -> ChatCompletionResponse:
        """Build response DTO from provider response."""
        return ChatCompletionResponse(
            id=response.id,
            created=response.created,
            model=model,
            choices=[
                ChatCompletionChoice(
                    index=0,
                    message=ChatMessage(
                        role="assistant",
                        content=response.content,
                        tool_calls=response.tool_calls,
                    ),
                    finish_reason=response.finish_reason,
                )
            ],
            usage=Usage(
                prompt_tokens=response.usage.get("prompt_tokens", 0),
                completion_tokens=response.usage.get("completion_tokens", 0),
                total_tokens=response.usage.get("total_tokens", 0),
            ),
        )

    def _get_default_model(self) -> str:
        """Get default model from registry."""
        free_models = self._model_registry.get_free_models()
        if free_models:
            return f"{free_models[0].provider_id}/{free_models[0].id}"
        return "opencode/gpt-5-nano"


def get_chat_service() -> ChatService:
    """Get the chat service singleton."""
    return ChatService.get_instance()
