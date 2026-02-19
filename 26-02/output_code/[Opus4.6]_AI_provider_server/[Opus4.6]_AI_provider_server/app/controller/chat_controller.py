from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, Query

from app.dto.chat import ChatRequestDTO, ChatResponseDTO
from app.service.ai_service import get_ai_service

router = APIRouter(tags=["Chat"])


@router.post("/chat")
async def chat(
    request: ChatRequestDTO,
    x_session_id: str | None = Header(default=None, alias="X-Session-ID"),
    session_id: str | None = Query(default=None, alias="sessionId"),
) -> dict[str, Any]:
    """Primary chat endpoint with automatic session management.

    Session ID can be provided via:
    - Request body: { "session_id": "..." }
    - HTTP Header: X-Session-ID
    - Query param: ?sessionId=...
    """
    # Priority: body > header > query
    effective_session_id = request.session_id or x_session_id or session_id

    ai_service = get_ai_service()
    result = await ai_service.chat(
        message=request.message,
        session_id=effective_session_id,
        title=request.title,
        system_prompt=request.system_prompt,
        model=request.model,
        provider=request.provider,
        create_session_if_invalid=request.create_session_if_invalid,
    )

    response_dto = ChatResponseDTO.from_chat_result(result)
    return {
        "data": response_dto.model_dump(),
        "meta": response_dto.meta,
    }
