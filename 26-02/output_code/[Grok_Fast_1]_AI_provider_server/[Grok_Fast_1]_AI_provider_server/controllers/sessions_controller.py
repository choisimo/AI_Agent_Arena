"""
Sessions controller for managing chat sessions.
"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Any

from services.ai_service import get_session_service
from dto.api_dto import (
    CreateSessionDto, SessionResponseDto, SessionListResponseDto,
    MessageListResponseDto, PromptRequestDto, ActionResponseDto
)


router = APIRouter()


@router.get("/sessions")
async def list_sessions(limit: int = 100, offset: int = 0) -> Dict[str, Any]:
    """List all sessions."""
    try:
        session_service = get_session_service()
        sessions = await session_service.list_sessions(limit=limit, offset=offset)

        session_data = [s.to_dict() for s in sessions]

        response_dto = SessionListResponseDto(
            sessions=session_data,
            meta={
                "count": len(session_data),
                "limit": limit,
                "offset": offset,
            }
        )

        return response_dto.to_json()

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list sessions: {str(e)}")


@router.post("/sessions")
async def create_session(session_data: CreateSessionDto) -> Dict[str, Any]:
    """Create a new session."""
    try:
        session_service = get_session_service()
        session = await session_service.create_session(
            title=session_data.title,
            provider=session_data.provider,
            model=session_data.model,
        )

        response_dto = SessionResponseDto(session=session.to_dict())
        return response_dto.to_json()

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create session: {str(e)}")


@router.get("/sessions/{session_id}")
async def get_session(session_id: str) -> Dict[str, Any]:
    """Get session by ID."""
    try:
        session_service = get_session_service()
        session = await session_service.get_session(session_id)

        response_dto = SessionResponseDto(session=session.to_dict())
        return response_dto.to_json()

    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str) -> Dict[str, Any]:
    """Delete a session."""
    try:
        session_service = get_session_service()
        await session_service.delete_session(session_id)

        response_dto = ActionResponseDto(action="deleted", target_id=session_id)
        return response_dto.model_dump()

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete session: {str(e)}")


@router.post("/sessions/{session_id}/abort")
async def abort_session(session_id: str) -> Dict[str, Any]:
    """Abort a session operation."""
    try:
        session_service = get_session_service()
        await session_service.abort_session(session_id)

        response_dto = ActionResponseDto(action="aborted", target_id=session_id)
        return response_dto.model_dump()

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to abort session: {str(e)}")


@router.get("/sessions/{session_id}/messages")
async def get_session_messages(session_id: str) -> Dict[str, Any]:
    """Get messages from a session."""
    try:
        session_service = get_session_service()
        messages = await session_service.get_session_messages(session_id)

        message_data = [m.to_dict() for m in messages]

        response_dto = MessageListResponseDto(
            messages=message_data,
            session_id=session_id,
            meta={"count": len(message_data)}
        )

        return response_dto.to_json()

    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")


@router.post("/sessions/{session_id}/prompt")
async def send_prompt(session_id: str, prompt_data: PromptRequestDto) -> Dict[str, Any]:
    """Send a prompt to a specific session."""
    try:
        from services.ai_service import get_ai_service
        ai_service = get_ai_service()

        result = await ai_service.prompt(
            session_id=session_id,
            message=prompt_data.message,
            options={
                "no_reply": prompt_data.no_reply,
                "create_if_invalid": prompt_data.create_if_invalid,
                "title": prompt_data.title,
                "temperature": prompt_data.temperature,
                "max_tokens": prompt_data.max_tokens,
            }
        )

        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send prompt: {str(e)}")
