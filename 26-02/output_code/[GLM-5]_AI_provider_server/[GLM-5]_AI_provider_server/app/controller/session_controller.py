"""Session controller for conversation management."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.dto.base import PaginatedResponse, PaginationParams, SuccessResponse
from app.dto.session import (
    SessionCreateRequest,
    SessionDTO,
    SessionDetailDTO,
    SessionUpdateRequest,
    PromptRequest,
    PromptResponse,
    MessageDTO,
    SessionAbortResponse,
)
from app.domain.session import SessionStatus
from app.service.session_service import SessionService, get_session_service

router = APIRouter(prefix="/sessions", tags=["Sessions"])


def get_session_service_dep() -> SessionService:
    """Dependency for session service."""
    return get_session_service()


@router.post("", response_model=SessionDTO)
async def create_session(
    request: SessionCreateRequest,
    service: Annotated[SessionService, Depends(get_session_service_dep)],
) -> SessionDTO:
    """Create a new session."""
    return await service.create(request)


@router.get("", response_model=PaginatedResponse[SessionDTO])
async def list_sessions(
    service: Annotated[SessionService, Depends(get_session_service_dep)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = Query(None),
) -> PaginatedResponse[SessionDTO]:
    """List sessions with pagination."""
    params = PaginationParams(page=page, page_size=page_size)
    status_filter = SessionStatus(status) if status else None
    
    items = await service.list(status=status_filter, limit=params.page_size)
    
    return PaginatedResponse.create(
        items=items,
        total=len(items),  # In production, get actual count from repo
        params=params,
    )


@router.get("/{session_id}", response_model=SessionDetailDTO)
async def get_session(
    session_id: str,
    service: Annotated[SessionService, Depends(get_session_service_dep)],
) -> SessionDetailDTO:
    """Get a session by ID."""
    session = await service.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
    return session


@router.patch("/{session_id}", response_model=SessionDTO)
async def update_session(
    session_id: str,
    request: SessionUpdateRequest,
    service: Annotated[SessionService, Depends(get_session_service_dep)],
) -> SessionDTO:
    """Update a session."""
    session = await service.update(session_id, request)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
    return session


@router.delete("/{session_id}", response_model=SuccessResponse)
async def delete_session(
    session_id: str,
    service: Annotated[SessionService, Depends(get_session_service_dep)],
) -> SuccessResponse:
    """Delete a session."""
    deleted = await service.delete(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
    return SuccessResponse(message=f"Session '{session_id}' deleted")


@router.post("/{session_id}/abort", response_model=SessionAbortResponse)
async def abort_session(
    session_id: str,
    service: Annotated[SessionService, Depends(get_session_service_dep)],
) -> SessionAbortResponse:
    """Abort a session."""
    aborted = await service.abort(session_id)
    if not aborted:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
    return SessionAbortResponse(session_id=session_id)


@router.post("/{session_id}/prompt", response_model=PromptResponse)
async def prompt_session(
    session_id: str,
    request: PromptRequest,
    service: Annotated[SessionService, Depends(get_session_service_dep)],
) -> PromptResponse:
    """Send a prompt to a session."""
    try:
        return await service.prompt(session_id, request)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{session_id}/messages", response_model=list[MessageDTO])
async def get_session_messages(
    session_id: str,
    service: Annotated[SessionService, Depends(get_session_service_dep)],
) -> list[MessageDTO]:
    """Get messages from a session."""
    return await service.get_messages(session_id)
