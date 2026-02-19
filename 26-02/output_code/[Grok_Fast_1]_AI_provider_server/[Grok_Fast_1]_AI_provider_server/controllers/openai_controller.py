"""
OpenAI-compatible API controller.
Provides OpenAI API compatible endpoints.
"""

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from typing import Dict, Any
import json
from datetime import datetime

from services.ai_service import get_ai_service, get_session_service
from dto.api_dto import (
    OpenAIChatRequestDto, OpenAIChatResponseDto,
    OpenAIResponsesRequestDto, OpenAIResponsesResponseDto
)
from config.settings import get_settings


router = APIRouter()


@router.post("/chat/completions")
async def chat_completions(
    request: Request,
    chat_request: OpenAIChatRequestDto,
    response: Response,
) -> Any:
    """OpenAI-compatible chat completions endpoint."""
    try:
        ai_service = get_ai_service()
        session_service = get_session_service()

        # Extract session ID
        session_id = getattr(request.state, 'session_id', None)

        # Resolve session
        session_result = await session_service.resolve_session({
            "sessionId": session_id,
            "createIfInvalid": True,
        })
        session = session_result["session"]

        if chat_request.stream:
            # Handle streaming
            return StreamingResponse(
                stream_openai_chat(chat_request, session.id),
                media_type="text/plain",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                }
            )
        else:
            # Handle regular response
            from domain.models import ChatRequest
            domain_request = ChatRequest(
                messages=[msg.model_dump() for msg in chat_request.messages],
                model=chat_request.model,
                temperature=chat_request.temperature or 1.0,
                max_tokens=chat_request.max_tokens,
                session_id=session.id,
            )

            result = await ai_service.chat(domain_request)

            response_dto = OpenAIChatResponseDto(
                response={"text": result.message.content},
                model=result.model,
                messages=chat_request.messages,
                usage=result.usage,
            )

            return response_dto.to_openai_format()

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chat completion failed: {str(e)}")


async def stream_openai_chat(chat_request: OpenAIChatRequestDto, session_id: str):
    """Stream OpenAI-compatible chat response."""
    ai_service = get_ai_service()

    from domain.models import ChatRequest
    domain_request = ChatRequest(
        messages=[msg.model_dump() for msg in chat_request.messages],
        model=chat_request.model,
        temperature=chat_request.temperature or 1.0,
        max_tokens=chat_request.max_tokens,
        session_id=session_id,
        stream=True,
    )

    try:
        async for chunk in ai_service.stream_chat(domain_request):
            # Format as OpenAI streaming response
            data = {
                "id": f"chatcmpl_{int(datetime.utcnow().timestamp())}",
                "object": "chat.completion.chunk",
                "created": int(datetime.utcnow().timestamp()),
                "model": chunk.model,
                "choices": [{
                    "index": 0,
                    "delta": {
                        "content": chunk.message.content,
                    },
                    "finish_reason": None,
                }],
            }
            yield f"data: {json.dumps(data)}\n\n"

        # Send final chunk
        final_data = {
            "id": f"chatcmpl_{int(datetime.utcnow().timestamp())}",
            "object": "chat.completion.chunk",
            "created": int(datetime.utcnow().timestamp()),
            "model": chat_request.model,
            "choices": [{
                "index": 0,
                "delta": {},
                "finish_reason": "stop",
            }],
        }
        yield f"data: {json.dumps(final_data)}\n\n"
        yield "data: [DONE]\n\n"

    except Exception as e:
        error_data = {
            "error": {
                "message": str(e),
                "type": "internal_error",
            }
        }
        yield f"data: {json.dumps(error_data)}\n\n"


@router.post("/responses")
async def responses(
    request: Request,
    responses_request: OpenAIResponsesRequestDto,
    response: Response,
) -> Any:
    """OpenAI responses API endpoint."""
    try:
        ai_service = get_ai_service()
        session_service = get_session_service()

        # Extract session ID
        session_id = getattr(request.state, 'session_id', None)

        # Resolve session
        session_result = await session_service.resolve_session({
            "sessionId": session_id,
            "createIfInvalid": True,
        })
        session = session_result["session"]

        if responses_request.stream:
            # Handle streaming
            return StreamingResponse(
                stream_openai_responses(responses_request, session.id),
                media_type="text/plain",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                }
            )
        else:
            # Handle regular response
            result = await ai_service.prompt(
                session_id=session.id,
                message=responses_request.extract_user_message(),
                options={
                    "temperature": responses_request.temperature,
                    "max_tokens": responses_request.max_output_tokens,
                }
            )

            response_dto = OpenAIResponsesResponseDto(
                response={"text": result["response"]["text"]},
                model=result["response"]["model"],
                input=responses_request.input,
                usage=result.get("usage"),
            )

            return response_dto.to_openai_format()

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Responses API failed: {str(e)}")


async def stream_openai_responses(responses_request: OpenAIResponsesRequestDto, session_id: str):
    """Stream OpenAI responses API."""
    ai_service = get_ai_service()

    try:
        result = await ai_service.prompt(
            session_id=session_id,
            message=responses_request.extract_user_message(),
            options={
                "temperature": responses_request.temperature,
                "max_tokens": responses_request.max_output_tokens,
            }
        )

        response_text = result["response"]["text"]

        # Send response created event
        created_data = {
            "id": f"resp_{int(datetime.utcnow().timestamp())}",
            "object": "response.created",
            "created_at": int(datetime.utcnow().timestamp()),
        }
        yield f"data: {json.dumps(created_data)}\n\n"

        # Send output item added
        item_data = {
            "id": f"resp_{int(datetime.utcnow().timestamp())}",
            "object": "response.output_item.added",
            "output_index": 0,
            "output": {
                "id": f"output_{int(datetime.utcnow().timestamp())}",
                "object": "response.output_item",
                "type": "text",
                "status": "in_progress",
                "content": [],
            },
        }
        yield f"data: {json.dumps(item_data)}\n\n"

        # Send content part added
        content_data = {
            "response_id": f"resp_{int(datetime.utcnow().timestamp())}",
            "output_index": 0,
            "content_index": 0,
            "content": {
                "type": "text",
                "id": f"content_{int(datetime.utcnow().timestamp())}",
                "object": "response.content_part",
                "text": {
                    "value": "",
                    "annotations": [],
                },
            },
        }
        yield f"data: {json.dumps(content_data)}\n\n"

        # Stream text deltas
        chunk_size = 10
        for i in range(0, len(response_text), chunk_size):
            chunk = response_text[i:i + chunk_size]
            delta_data = {
                "response_id": f"resp_{int(datetime.utcnow().timestamp())}",
                "output_index": 0,
                "content_index": 0,
                "delta": chunk,
            }
            yield f"data: {json.dumps(delta_data)}\n\n"
            await asyncio.sleep(0.01)  # Small delay for streaming effect

        # Send content done
        done_data = {
            "response_id": f"resp_{int(datetime.utcnow().timestamp())}",
            "output_index": 0,
            "content_index": 0,
        }
        yield f"data: {json.dumps(done_data)}\n\n"

        # Send response completed
        completed_data = {
            "response_id": f"resp_{int(datetime.utcnow().timestamp())}",
            "object": "response.completed",
            "status": "completed",
            "usage": result.get("usage", {
                "input_tokens": 0,
                "output_tokens": len(response_text.split()),
                "total_tokens": len(response_text.split()),
            }),
        }
        yield f"data: {json.dumps(completed_data)}\n\n"

        # Send done
        yield "data: {\"object\": \"response.done\"}\n\n"

    except Exception as e:
        error_data = {
            "error": {
                "message": str(e),
                "type": "internal_error",
            }
        }
        yield f"data: {json.dumps(error_data)}\n\n"
