"""Session management controller."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..dto.session import CreateSessionRequest, PromptRequest
from ..middleware.auth import require_api_key
from ..services.ai_service import get_ai_service
from ..services.session_service import get_session_service
from ..utils.response import action_response, created, listed, ok

router = APIRouter(prefix="/sessions", tags=["Sessions"])


@router.get("")
async def list_sessions(api_key=Depends(require_api_key)) -> dict:
    service = get_session_service()
    sessions = await service.list_sessions()
    return listed(sessions, {"total": len(sessions)})


@router.post("")
async def create_session(
    body: CreateSessionRequest,
    api_key=Depends(require_api_key),
) -> dict:
    service = get_session_service()
    session = await service.create(body.title)
    return created(session)


@router.get("/{session_id}")
async def get_session(session_id: str, api_key=Depends(require_api_key)) -> dict:
    service = get_session_service()
    session = await service.get(session_id)
    return ok(session)


@router.delete("/{session_id}")
async def delete_session(session_id: str, api_key=Depends(require_api_key)) -> dict:
    service = get_session_service()
    await service.delete(session_id)
    return action_response("deleted", session_id)


@router.post("/{session_id}/abort")
async def abort_session(session_id: str, api_key=Depends(require_api_key)) -> dict:
    service = get_session_service()
    await service.abort(session_id)
    return action_response("aborted", session_id)


@router.get("/{session_id}/messages")
async def get_messages(session_id: str, api_key=Depends(require_api_key)) -> dict:
    service = get_session_service()
    messages = await service.get_messages(session_id)
    return listed(messages, {"session_id": session_id, "total": len(messages)})


@router.post("/{session_id}/prompt")
async def prompt_session(
    session_id: str,
    body: PromptRequest,
    api_key=Depends(require_api_key),
) -> dict:
    session_service = get_session_service()
    ai_service = get_ai_service()

    resolution = await session_service.resolve(
        session_id=session_id,
        title=body.title,
        create_if_invalid=body.create_if_invalid,
    )

    response = await ai_service.prompt_session(
        session_id=resolution.session_id,
        message=body.message,
        no_reply=body.no_reply,
    )

    meta = {"timestamp": __import__("datetime").datetime.utcnow().isoformat()}
    if resolution.is_new:
        meta["sessionCreated"] = True
        meta["actualSessionId"] = resolution.session_id
        if resolution.original_session_id:
            meta["originalSessionId"] = resolution.original_session_id

    return ok(response, meta)
