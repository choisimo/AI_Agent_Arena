"""
Business logic services for the AI Provider Server.
"""

import asyncio
import uuid
import time
from typing import Dict, List, Optional, Any, AsyncGenerator
from datetime import datetime

from domain.models import (
    Provider, Model, Session, Message, ChatRequest, ChatResponse,
    SessionStatus, MessageRole
)
from adapters.provider_adapter import create_adapter, ProviderAdapter, ProviderError
from repositories.base_repository import (
    get_session_repository, get_model_repository, get_vector_repository,
    SessionRepository, ModelRepository, VectorRepository
)
from config.settings import get_settings


class ServiceError(Exception):
    """Base exception for service errors."""
    pass


class ProviderNotFoundError(ServiceError):
    """Provider not found."""
    pass


class ModelNotAvailableError(ServiceError):
    """Model not available."""
    pass


class SessionNotFoundError(ServiceError):
    """Session not found."""
    pass


class ProviderService:
    """Service for managing AI providers."""

    def __init__(self):
        self.settings = get_settings()
        self.adapters: Dict[str, ProviderAdapter] = {}
        self.model_repo = get_model_repository()

    async def initialize_providers(self) -> None:
        """Initialize all configured providers."""
        for provider_id, provider_config in self.settings.enabled_providers.items():
            try:
                provider = Provider(
                    id=provider_id,
                    name=provider_config.name or provider_id,
                    type=provider_config.type,
                    auth_type=provider_config.auth_type,
                    base_url=provider_config.base_url,
                    api_key=provider_config.api_key,
                    device_code=provider_config.device_code,
                    enabled=provider_config.enabled,
                    models=provider_config.models,
                    topology_priority=provider_config.topology_priority,
                    rate_limit=provider_config.rate_limit,
                    timeout=provider_config.timeout,
                    retries=provider_config.retries,
                )

                adapter = create_adapter(provider)
                if await adapter.authenticate():
                    self.adapters[provider_id] = adapter
                    print(f"[PROVIDER] Initialized {provider_id}")
                else:
                    print(f"[PROVIDER] Failed to authenticate {provider_id}")

            except Exception as e:
                print(f"[PROVIDER] Failed to initialize {provider_id}: {e}")

    async def get_provider(self, provider_id: str) -> ProviderAdapter:
        """Get a provider adapter."""
        if provider_id not in self.adapters:
            raise ProviderNotFoundError(f"Provider {provider_id} not found or not initialized")
        return self.adapters[provider_id]

    async def list_providers(self) -> List[Provider]:
        """List all configured providers."""
        providers = []
        for provider_id, adapter in self.adapters.items():
            providers.append(adapter.provider)
        return providers

    async def resolve_model(self, model_id: str) -> str:
        """Resolve model ID to actual model name, handling fallbacks."""
        # First, try to find the model directly
        for adapter in self.adapters.values():
            model = adapter.get_model(model_id)
            if model and model.is_available():
                return model_id

        # If not found, try to find a similar model from available providers
        for adapter in self.adapters.values():
            models = await adapter.get_models_cached()
            for model in models:
                if model.is_available() and (
                    model_id in model.id or
                    model_id in model.name or
                    model_id.lower() in model.name.lower()
                ):
                    return model.id

        # If still not found, use the first available model
        for adapter in self.adapters.values():
            models = await adapter.get_models_cached()
            available_models = [m for m in models if m.is_available()]
            if available_models:
                return available_models[0].id

        raise ModelNotAvailableError(f"No available model found for {model_id}")

    async def get_available_models(self) -> List[Model]:
        """Get all available models from all providers."""
        all_models = []
        for adapter in self.adapters.values():
            try:
                models = await adapter.get_models_cached()
                all_models.extend(models)
            except Exception as e:
                print(f"[PROVIDER] Failed to get models from {adapter.provider.id}: {e}")
        return all_models


class SessionService:
    """Service for managing chat sessions."""

    def __init__(self):
        self.repo = get_session_repository()

    async def create_session(
        self,
        title: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Session:
        """Create a new session."""
        session_id = str(uuid.uuid4())
        session = Session(
            id=session_id,
            title=title or f"Session {session_id[:8]}",
            provider=provider,
            model=model,
        )
        return await self.repo.create(session)

    async def get_session(self, session_id: str) -> Session:
        """Get session by ID."""
        try:
            return await self.repo.get(session_id)
        except Exception:
            raise SessionNotFoundError(f"Session {session_id} not found")

    async def resolve_session(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Resolve session, creating if necessary."""
        session_id = params.get("sessionId")
        title = params.get("title")
        create_if_invalid = params.get("createIfInvalid", True)

        if session_id:
            try:
                session = await self.get_session(session_id)
                return {"sessionId": session.id, "session": session, "isNew": False}
            except SessionNotFoundError:
                if not create_if_invalid:
                    raise

        # Create new session
        session = await self.create_session(title=title)
        return {"sessionId": session.id, "session": session, "isNew": True}

    async def add_message_to_session(
        self,
        session_id: str,
        role: MessageRole,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Session:
        """Add a message to a session."""
        session = await self.get_session(session_id)
        message = Message(
            id=f"{role.value}_{int(time.time())}_{len(session.messages)}",
            role=role,
            content=content,
            metadata=metadata or {},
        )
        session.add_message(message)
        return await self.repo.update(session)

    async def get_session_messages(self, session_id: str) -> List[Message]:
        """Get messages from a session."""
        session = await self.get_session(session_id)
        return session.messages

    async def list_sessions(self, limit: int = 100, offset: int = 0) -> List[Session]:
        """List all sessions."""
        return await self.repo.list(limit=limit, offset=offset)

    async def delete_session(self, session_id: str) -> None:
        """Delete a session."""
        await self.repo.delete(session_id)

    async def abort_session(self, session_id: str) -> None:
        """Abort a session operation."""
        session = await self.get_session(session_id)
        session.status = SessionStatus.ABORTED
        session.updated_at = datetime.utcnow()
        await self.repo.update(session)


class AIService:
    """Service for AI chat completions."""

    def __init__(self):
        self.provider_service = ProviderService()
        self.session_service = SessionService()

    async def initialize(self) -> None:
        """Initialize the AI service."""
        await self.provider_service.initialize_providers()

    async def chat(self, request: ChatRequest) -> ChatResponse:
        """Perform chat completion."""
        # Resolve provider and model
        provider_id = request.provider
        if not provider_id:
            # Auto-select provider based on topology priority
            providers = await self.provider_service.list_providers()
            if not providers:
                raise ServiceError("No providers available")
            provider_id = min(providers, key=lambda p: p.topology_priority).id

        provider_adapter = await self.provider_service.get_provider(provider_id)

        model = request.model or await self.provider_service.resolve_model(request.model or "default")

        # Perform the chat completion
        try:
            response = await provider_adapter.chat_completion(request, model)

            # Store in session if provided
            if request.session_id:
                await self.session_service.add_message_to_session(
                    request.session_id,
                    MessageRole.USER,
                    request.messages[-1]["content"] if request.messages else "",
                )
                await self.session_service.add_message_to_session(
                    request.session_id,
                    MessageRole.ASSISTANT,
                    response.message.content,
                    {"model": model, "provider": provider_id},
                )

            return response

        except ProviderError as e:
            raise ServiceError(f"Provider error: {e}")

    async def stream_chat(self, request: ChatRequest) -> AsyncGenerator[ChatResponse, None]:
        """Stream chat completion."""
        # Resolve provider and model
        provider_id = request.provider
        if not provider_id:
            providers = await self.provider_service.list_providers()
            if not providers:
                raise ServiceError("No providers available")
            provider_id = min(providers, key=lambda p: p.topology_priority).id

        provider_adapter = await self.provider_service.get_provider(provider_id)

        model = request.model or await self.provider_service.resolve_model(request.model or "default")

        # Perform streaming chat completion
        try:
            async for chunk in provider_adapter.stream_chat_completion(request, model):
                yield chunk

        except ProviderError as e:
            raise ServiceError(f"Provider error: {e}")

    async def prompt(
        self,
        session_id: str,
        message: str,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Send a prompt to a session."""
        options = options or {}

        # Get or create session
        session_result = await self.session_service.resolve_session({
            "sessionId": session_id,
            "createIfInvalid": True,
        })
        session = session_result["session"]

        # Add user message
        await self.session_service.add_message_to_session(
            session.id, MessageRole.USER, message
        )

        # Create chat request
        messages = [{"role": "user", "content": message}]
        if options.get("system_prompt"):
            messages.insert(0, {"role": "system", "content": options["system_prompt"]})

        chat_request = ChatRequest(
            messages=messages,
            model=session.model,
            temperature=options.get("temperature", 0.7),
            max_tokens=options.get("max_tokens"),
            session_id=session.id,
        )

        # Get response
        response = await self.chat(chat_request)

        result = {
            "sessionId": session.id,
            "response": {
                "text": response.message.content,
                "model": response.model,
                "provider": response.provider,
            },
            "usage": response.usage,
        }

        if session_result["isNew"]:
            result["sessionCreated"] = True

        return result


class ModelUpdateService:
    """Service for updating model information from providers."""

    def __init__(self):
        self.provider_service = ProviderService()
        self.model_repo = get_model_repository()
        self.update_interval = get_settings().model_update_interval_hours * 3600

    async def update_models(self) -> None:
        """Update model information from all providers."""
        print("[MODEL_UPDATE] Starting model update...")

        all_models = await self.provider_service.get_available_models()

        for model in all_models:
            try:
                await self.model_repo.store_model(model)
                print(f"[MODEL_UPDATE] Updated model {model.id}")
            except Exception as e:
                print(f"[MODEL_UPDATE] Failed to update model {model.id}: {e}")

        print("[MODEL_UPDATE] Model update completed")

    async def start_background_updates(self) -> None:
        """Start background model updates."""
        if not get_settings().model_auto_update_enabled:
            return

        while True:
            try:
                await self.update_models()
            except Exception as e:
                print(f"[MODEL_UPDATE] Background update failed: {e}")

            await asyncio.sleep(self.update_interval)


class LifecycleService:
    """Service for managing application lifecycle."""

    def __init__(self):
        self.ai_service = AIService()
        self.model_update_service = ModelUpdateService()

    async def startup(self) -> None:
        """Application startup tasks."""
        print("[LIFECYCLE] Starting up...")

        # Initialize AI service
        await self.ai_service.initialize()

        # Start background model updates
        asyncio.create_task(self.model_update_service.start_background_updates())

        print("[LIFECYCLE] Startup complete")

    async def shutdown(self) -> None:
        """Application shutdown tasks."""
        print("[LIFECYCLE] Shutting down...")
        # Cleanup tasks if needed
        print("[LIFECYCLE] Shutdown complete")


# Global service instances
_ai_service: Optional[AIService] = None
_session_service: Optional[SessionService] = None
_provider_service: Optional[ProviderService] = None


def get_ai_service() -> AIService:
    """Get the global AI service instance."""
    global _ai_service
    if _ai_service is None:
        _ai_service = AIService()
    return _ai_service


def get_session_service() -> SessionService:
    """Get the global session service instance."""
    global _session_service
    if _session_service is None:
        _session_service = SessionService()
    return _session_service


def get_provider_service() -> ProviderService:
    """Get the global provider service instance."""
    global _provider_service
    if _provider_service is None:
        _provider_service = ProviderService()
    return _provider_service
