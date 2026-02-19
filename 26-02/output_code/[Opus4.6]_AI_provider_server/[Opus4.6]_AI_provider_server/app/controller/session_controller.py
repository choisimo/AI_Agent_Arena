from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.dto.session import CreateSessionDTO
from app.service.session_service import get_session_service

router = APIRouter(prefix="/sessions", tags=["Sessions"])


@router.get("")
async def list_sessions() -> dict[str, Any]:
    service = get_session_service()
    sessions = await service.list_all()
    return {"data": sessions, "meta": {"total": len(sessions)}}


@router.post("", status_code=201)
async def create_session(request: CreateSessionDTO) -> dict[str, Any]:
    service = get_session_service()
    session = await service.create(request.title)
    return {"data": session}


@router.get("/{session_id}")
async def get_session(session_id: str) -> dict[str, Any]:
    service = get_session_service()
    session = await service.get(session_id)
    return {"data": session}


@router.delete("/{session_id}")
async def delete_session(session_id: str) -> dict[str, Any]:
    service = get_session_service()
    await service.delete(session_id)
    return {"data": {"action": "deleted", "id": session_id}}


@router.post("/{session_id}/abort")
async def abort_session(session_id: str) -> dict[str, Any]:
    service = get_session_service()
    await service.abort(session_id)
    return {"data": {"action": "aborted", "id": session_id}}


@router.get("/{session_id}/messages")
async def get_session_messages(session_id: str) -> dict[str, Any]:
    service = get_session_service()
    messages = await service.get_messages(session_id)
    return {"data": messages, "meta": {"session_id": session_id, "total": len(messages)}}
