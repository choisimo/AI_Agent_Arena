"""
Chat controller for handling chat completions.
"""

import asyncio
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from typing import Dict, Any

from services.ai_service import get_ai_service
from dto.api_dto import ChatRequestDto, ChatResponseDto
from config.settings import get_settings


router = APIRouter()


@router.post("/chat")
async def chat_completion(
    request: Request,
    chat_request: ChatRequestDto,
) -> Dict[str, Any]:
    """Handle chat completion requests."""
    try:
        ai_service = get_ai_service()

        # Extract session ID from request
        session_id = getattr(request.state, 'session_id', None)

        # Create domain request
        domain_request = chat_request.with_external_session_id(session_id)

        if domain_request.stream:
            # Handle streaming response
            return StreamingResponse(
                stream_chat_response(domain_request),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                }
            )
        else:
            # Handle regular response
            response = await ai_service.chat(domain_request)

            response_dto = ChatResponseDto(
                session_id=session_id or "",
                response={
                    "text": response.message.content,
                    "role": response.message.role.value,
                },
                model=response.model,
                provider=response.provider,
                usage=response.usage,
            )

            return {
                "data": response_dto.model_dump(),
                "meta": response_dto.get_meta(),
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chat completion failed: {str(e)}")


async def stream_chat_response(chat_request: ChatRequestDto):
    """Stream chat response as Server-Sent Events."""
    ai_service = get_ai_service()

    try:
        async for chunk in ai_service.stream_chat(chat_request):
            # Format as SSE
            data = {
                "type": "chunk",
                "data": {
                    "text": chunk.message.content,
                    "model": chunk.model,
                    "provider": chunk.provider,
                }
            }
            yield f"data: {data}\n\n"

        # Send completion event
        yield "data: {\"type\": \"done\"}\n\n"

    except Exception as e:
        error_data = {
            "type": "error",
            "error": str(e)
        }
        yield f"data: {error_data}\n\n"
