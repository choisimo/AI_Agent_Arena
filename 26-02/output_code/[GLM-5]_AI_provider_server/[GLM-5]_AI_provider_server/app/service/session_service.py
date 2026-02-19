"""Session service for managing conversation sessions."""

from typing import Any

import structlog

from app.domain.session import MessageRole, Session, SessionStatus, SessionSummary
from app.dto.session import (
    SessionCreateRequest,
    SessionDTO,
    SessionDetailDTO,
    SessionUpdateRequest,
    PromptRequest,
    PromptResponse,
    MessageDTO,
)
from app.repository.session import get_session_repository
from app.service.chat_service import get_chat_service

logger = structlog.get_logger()


class SessionService:
    """Service for session management."""

    _instance: "SessionService | None" = None

    def __init__(self) -> None:
        self._repo = get_session_repository()
        self._chat_service = get_chat_service()

    @classmethod
    def get_instance(cls) -> "SessionService":
        """Get singleton instance."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def create(self, request: SessionCreateRequest) -> SessionDTO:
        """Create a new session."""
        session = await self._repo.create(
            title=request.title,
            system_prompt=request.system_prompt,
            provider_id=request.provider_id,
            model_id=request.model_id,
            metadata=request.metadata,
        )
        return self._to_dto(session)

    async def get(self, session_id: str) -> SessionDetailDTO | None:
        """Get a session by ID with messages."""
        session = await self._repo.get_by_id(session_id)
        if not session:
            return None
        return self._to_detail_dto(session)

    async def list(
        self, status: SessionStatus | None = None, limit: int = 100
    ) -> list[SessionDTO]:
        """List sessions with optional filtering."""
        summaries = await self._repo.get_summaries(status, limit)
        return [
            SessionDTO(
                id=s.id,
                title=s.title,
                status=s.status.value,
                message_count=s.message_count,
                provider_id=s.provider_id,
                model_id=s.model_id,
                created_at=s.created_at,
                updated_at=s.updated_at,
            )
            for s in summaries
        ]

    async def update(self, session_id: str, request: SessionUpdateRequest) -> SessionDTO | None:
        """Update a session."""
        session = await self._repo.get_by_id(session_id)
        if not session:
            return None

        if request.title is not None:
            session.title = request.title
        if request.system_prompt is not None:
            session.system_prompt = request.system_prompt
        if request.provider_id is not None:
            session.provider_id = request.provider_id
        if request.model_id is not None:
            session.model_id = request.model_id
        if request.metadata is not None:
            session.metadata = request.metadata

        await self._repo.save(session)
        return self._to_dto(session)

    async def delete(self, session_id: str) -> bool:
        """Delete a session."""
        return await self._repo.delete(session_id)

    async def abort(self, session_id: str) -> bool:
        """Abort a session."""
        return await self._repo.set_status(session_id, SessionStatus.ABORTED)

    async def prompt(self, session_id: str, request: PromptRequest) -> PromptResponse:
        """Send a prompt to a session."""
        session = await self._repo.get_by_id(session_id)
        if not session:
            raise ValueError(f"Session '{session_id}' not found")

        # Add system prompt if provided and session is new
        if request.system_prompt and session.message_count == 0:
            session.add_system_message(request.system_prompt)

        # Add user message
        session.add_user_message(request.message)

        # Get chat completion
        result = await self._chat_service.chat_with_session(
            session_id=session.id,
            message=request.message,
            model=request.model_id if hasattr(request, "model_id") else session.model_id,
            system_prompt=None,  # Already added
        )

        return PromptResponse(
            session_id=session.id,
            message_id=result["message_id"],
            response=result["response"],
            provider=result.get("provider", ""),
            model=result.get("model", ""),
            usage=result.get("usage", {}),
        )

    async def get_messages(self, session_id: str) -> list[MessageDTO]:
        """Get messages from a session."""
        session = await self._repo.get_by_id(session_id)
        if not session:
            return []

        return [
            MessageDTO(
                id=msg.id,
                role=msg.role.value,
                content=msg.text_content,
                created_at=msg.created_at,
            )
            for msg in session.messages
        ]

    async def resolve_session(
        self, session_id: str | None, title: str = "New Session", create_if_invalid: bool = True
    ) -> dict[str, Any]:
        """Resolve a session, creating if necessary."""
        if session_id:
            session = await self._repo.get_by_id(session_id)
            if session:
                return {
                    "sessionId": session.id,
                    "isNew": False,
                    "originalSessionId": session_id,
                }

        if create_if_invalid:
            session = await self._repo.create(title=title)
            return {
                "sessionId": session.id,
                "isNew": True,
                "originalSessionId": session_id,
            }

        raise ValueError(f"Session '{session_id}' not found")

    def _to_dto(self, session: Session) -> SessionDTO:
        """Convert session to DTO."""
        return SessionDTO(
            id=session.id,
            title=session.title,
            status=session.status.value,
            message_count=session.message_count,
            provider_id=session.provider_id,
            model_id=session.model_id,
            created_at=session.created_at,
            updated_at=session.updated_at,
        )

    def _to_detail_dto(self, session: Session) -> SessionDetailDTO:
        """Convert session to detail DTO."""
        return SessionDetailDTO(
            id=session.id,
            title=session.title,
            status=session.status.value,
            message_count=session.message_count,
            provider_id=session.provider_id,
            model_id=session.model_id,
            created_at=session.created_at,
            updated_at=session.updated_at,
            messages=[
                MessageDTO(
                    id=msg.id,
                    role=msg.role.value,
                    content=msg.text_content,
                    created_at=msg.created_at,
                )
                for msg in session.messages
            ],
            system_prompt=session.system_prompt,
            metadata=session.metadata,
        )


def get_session_service() -> SessionService:
    """Get the session service singleton."""
    return SessionService.get_instance()
