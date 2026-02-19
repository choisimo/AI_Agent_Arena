"""
AI Chat Service

Business logic for AI chat interactions including:
- Session management
- Provider chain with fallback
- Response text extraction
- Token counting
"""

from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime
import uuid

from app.domain.models import (
    ChatSession, ChatMessage, ChatResponse, 
    TokenUsage, AIModel, ProviderStatus
)
from app.service.provider_service import (
    get_provider_service, ModelNotFoundError, ProviderError
)
from app.repository import get_session_repository


class ChatError(Exception):
    """Chat service error"""
    pass


class EmptyResponseError(ChatError):
    """Empty response from AI provider"""
    def __init__(self, message: str, details: Dict = None):
        self.details = details or {}
        super().__init__(message)


class ProviderChainError(ChatError):
    """All providers in chain failed"""
    def __init__(self, attempts: List[Dict[str, Any]]):
        self.attempts = attempts
        super().__init__("All providers in chain failed")


class AIService:
    """Core AI service for chat interactions"""
    
    def __init__(self):
        self.provider_service = get_provider_service()
        self.session_repo = get_session_repository()
    
    async def chat(
        self,
        message: str,
        session_id: Optional[str] = None,
        title: str = "Chat Session",
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        top_p: Optional[float] = None,
        create_session_if_invalid: bool = True,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Main chat method with automatic session management and provider fallback
        
        Args:
            message: User message
            session_id: Existing session ID (optional)
            title: Title for new session
            system_prompt: System prompt to inject
            model: Model ID to use
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            top_p: Nucleus sampling parameter
            create_session_if_invalid: Create new session if ID is invalid
        
        Returns:
            Chat result with response and metadata
        """
        request_time = datetime.utcnow().isoformat()
        
        # 1. Resolve session
        session_result = await self._resolve_session(
            session_id=session_id,
            title=title,
            create_if_invalid=create_session_if_invalid
        )
        resolved_session_id = session_result["session_id"]
        is_new_session = session_result["is_new"]
        
        # 2. Inject system prompt for new sessions
        system_prompt_injected = False
        if is_new_session and system_prompt:
            system_prompt_injected = await self._inject_system_prompt(
                resolved_session_id,
                system_prompt
            )
        
        # 3. Resolve model and provider
        provider_id, model_id = await self._resolve_model(model)
        
        # 4. Send message to provider with fallback chain
        response, used_provider, attempts = await self._execute_with_fallback(
            session_id=resolved_session_id,
            provider_id=provider_id,
            model_id=model_id,
            message=message,
            temperature=temperature,
            max_tokens=max_tokens,
            top_p=top_p,
            **kwargs
        )
        
        # 5. Extract and validate response text
        response_text = self._extract_response_text(response)
        
        if not response_text or not response_text.strip():
            raise EmptyResponseError(
                "AI provider returned empty response",
                {
                    "provider": used_provider,
                    "response": response,
                    "attempts": attempts
                }
            )
        
        # 6. Add user message and AI response to session
        session = await self.session_repo.get_by_id(resolved_session_id)
        if session:
            session.add_message(ChatMessage(role="user", content=message))
            session.add_message(ChatMessage(role="assistant", content=response_text))
            await self.session_repo.save(session)
        
        return {
            "session_id": resolved_session_id,
            "session_created": is_new_session,
            "original_session_id": session_result.get("original_session_id"),
            "message_id": response.get("id") or str(uuid.uuid4()),
            "response": {"text": response_text},
            "system_prompt_injected": system_prompt_injected,
            "_meta": {
                "provider": used_provider,
                "timestamp": request_time,
                "attempts": attempts if len(attempts) > 1 else None,
            }
        }
    
    async def _resolve_session(
        self,
        session_id: Optional[str],
        title: str,
        create_if_invalid: bool
    ) -> Dict[str, Any]:
        """Resolve session, creating new if needed"""
        if session_id:
            session = await self.session_repo.get_by_id(session_id)
            if session:
                return {
                    "session_id": session_id,
                    "is_new": False,
                    "original_session_id": session_id
                }
            
            if not create_if_invalid:
                raise ChatError(f"Session not found: {session_id}")
        
        # Create new session
        new_session = ChatSession(
            id=str(uuid.uuid4()),
            title=title,
        )
        await self.session_repo.save(new_session)
        
        return {
            "session_id": new_session.id,
            "is_new": True,
            "original_session_id": session_id
        }
    
    async def _inject_system_prompt(
        self,
        session_id: str,
        system_prompt: str
    ) -> bool:
        """Inject system prompt into session"""
        try:
            session = await self.session_repo.get_by_id(session_id)
            if not session:
                return False
            
            session.add_message(ChatMessage(role="system", content=system_prompt))
            await self.session_repo.save(session)
            return True
        except Exception:
            return False
    
    async def _resolve_model(self, model_id: Optional[str]) -> Tuple[str, str]:
        """Resolve model to provider and model IDs"""
        if model_id:
            try:
                return await self.provider_service.resolve_model(model_id)
            except ModelNotFoundError:
                pass
        
        # Use default model
        default = await self.provider_service.get_default_model()
        if default:
            return (default.provider_id, default.id)
        
        raise ChatError("No available models found")
    
    async def _execute_with_fallback(
        self,
        session_id: str,
        provider_id: str,
        model_id: str,
        message: str,
        **kwargs
    ) -> Tuple[Dict[str, Any], str, List[Dict[str, Any]]]:
        """Execute chat with fallback chain"""
        attempts = []
        
        # Get fallback chain
        fallback_chain = [provider_id] + await self.provider_service.get_fallback_chain(provider_id)
        
        for attempt_provider_id in fallback_chain:
            try:
                provider = await self.provider_service.get_provider(attempt_provider_id)
                if not provider or not provider.is_connected:
                    attempts.append({
                        "provider": attempt_provider_id,
                        "error": "Provider not connected"
                    })
                    continue
                
                # Get connection
                from app.providers.connection import ConnectionManager
                from app.config.settings import get_config
                
                config = self._get_provider_config(attempt_provider_id)
                if not config:
                    attempts.append({
                        "provider": attempt_provider_id,
                        "error": "No configuration found"
                    })
                    continue
                
                connection_manager = ConnectionManager()
                connection = await connection_manager.get_connection(provider, config)
                
                # Prepare messages
                messages = await self._prepare_messages(session_id, message)
                
                # Send request
                response_data = None
                async for chunk in connection.chat_completion(
                    model_id=model_id,
                    messages=messages,
                    stream=False,
                    **kwargs
                ):
                    response_data = chunk
                
                if response_data:
                    return (response_data, f"{attempt_provider_id}/{model_id}", attempts)
                
                attempts.append({
                    "provider": attempt_provider_id,
                    "error": "Empty response"
                })
            
            except Exception as e:
                attempts.append({
                    "provider": attempt_provider_id,
                    "error": str(e)
                })
        
        raise ProviderChainError(attempts)
    
    async def _prepare_messages(
        self,
        session_id: str,
        new_message: str
    ) -> List[Dict[str, str]]:
        """Prepare messages for API call"""
        messages = []
        
        # Get session history
        session = await self.session_repo.get_by_id(session_id)
        if session:
            for msg in session.get_context_messages(max_messages=20):
                messages.append(msg.to_openai_format())
        
        # Add new message
        messages.append({"role": "user", "content": new_message})
        
        return messages
    
    def _extract_response_text(self, response: Any) -> str:
        """Extract text from various response formats"""
        if not response:
            return ""
        
        # Method 1: OpenAI format
        if isinstance(response, dict):
            choices = response.get("choices", [])
            if choices and len(choices) > 0:
                message = choices[0].get("message", {})
                if message:
                    return message.get("content", "")
            
            # Method 2: Direct text
            if "text" in response:
                return response["text"]
            
            # Method 3: Content field
            if "content" in response and isinstance(response["content"], str):
                return response["content"]
            
            # Method 4: Parts array
            parts = response.get("parts", [])
            if parts:
                texts = [
                    part.get("text", "")
                    for part in parts
                    if part.get("type") == "text"
                ]
                return "".join(texts)
            
            # Method 5: Nested assistant parts
            assistant = response.get("info", {}).get("assistant", {})
            if assistant:
                parts = assistant.get("parts", [])
                texts = [
                    part.get("text", "")
                    for part in parts
                    if part.get("type") == "text"
                ]
                return "".join(texts)
        
        # Method 6: String response
        if isinstance(response, str):
            return response
        
        return ""
    
    def _get_provider_config(self, provider_id: str):
        """Get provider configuration"""
        config = get_config()
        for pc in config.providers:
            if pc.id == provider_id:
                return pc
        return None
    
    async def stream_chat(
        self,
        message: str,
        session_id: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs
    ):
        """Stream chat responses"""
        # Resolve session
        session_result = await self._resolve_session(
            session_id=session_id,
            title="Streaming Chat",
            create_if_invalid=True
        )
        resolved_session_id = session_result["session_id"]
        
        # Resolve model
        provider_id, model_id = await self._resolve_model(model)
        
        # Get connection
        provider = await self.provider_service.get_provider(provider_id)
        config = self._get_provider_config(provider_id)
        
        if not provider or not config:
            raise ChatError(f"Provider not available: {provider_id}")
        
        from app.providers.connection import ConnectionManager
        connection_manager = ConnectionManager()
        connection = await connection_manager.get_connection(provider, config)
        
        # Prepare messages
        messages = await self._prepare_messages(resolved_session_id, message)
        
        # Stream response
        full_response = []
        async for chunk in connection.chat_completion(
            model_id=model_id,
            messages=messages,
            stream=True,
            **kwargs
        ):
            if chunk.get("done"):
                break
            
            # Extract delta
            choices = chunk.get("choices", [])
            if choices:
                delta = choices[0].get("delta", {})
                content = delta.get("content", "")
                if content:
                    full_response.append(content)
                    yield chunk
        
        # Save to session
        session = await self.session_repo.get_by_id(resolved_session_id)
        if session:
            session.add_message(ChatMessage(role="user", content=message))
            session.add_message(ChatMessage(
                role="assistant",
                content="".join(full_response)
            ))
            await self.session_repo.save(session)


# Global service instance
_ai_service: Optional[AIService] = None


def get_ai_service() -> AIService:
    """Get AI service instance"""
    global _ai_service
    if _ai_service is None:
        _ai_service = AIService()
    return _ai_service
