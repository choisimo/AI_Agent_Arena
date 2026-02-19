from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncGenerator
from typing import Any

from app.dto.openai import OpenAIStreamChunkDTO
from app.util.token_counter import estimate_tokens


async def openai_stream_generator(
    response_text: str,
    model: str,
    prompt_tokens: int = 0,
    chunk_size: int = 20,
    include_usage: bool = False,
) -> AsyncGenerator[str, None]:
    """Generate SSE chunks in OpenAI streaming format."""
    request_id = f"chatcmpl-{uuid.uuid4().hex[:24]}"
    chunk_dto = OpenAIStreamChunkDTO(request_id=request_id, model=model)

    # First chunk with role
    yield f"data: {json.dumps(chunk_dto.first_chunk())}\n\n"

    # Content chunks
    for i in range(0, len(response_text), chunk_size):
        content = response_text[i : i + chunk_size]
        yield f"data: {json.dumps(chunk_dto.content_chunk(content))}\n\n"
        await asyncio.sleep(0)

    # Final chunk
    usage = None
    if include_usage:
        completion_tokens = estimate_tokens(response_text)
        usage = {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        }
    yield f"data: {json.dumps(chunk_dto.final_chunk(usage))}\n\n"
    yield "data: [DONE]\n\n"


async def responses_stream_generator(
    response_text: str,
    model: str,
    input_tokens: int = 0,
    chunk_size: int = 20,
) -> AsyncGenerator[str, None]:
    """Generate SSE chunks in OpenAI Responses API streaming format."""
    request_id = f"resp_{uuid.uuid4().hex[:24]}"
    message_id = f"msg_{uuid.uuid4().hex[:24]}"
    import time

    created_at = int(time.time())

    # response.created
    yield _sse_event(
        "response.created",
        {
            "response": {
                "id": request_id,
                "object": "response",
                "created_at": created_at,
                "model": model,
                "status": "in_progress",
                "output": [],
            }
        },
    )

    # output_item.added
    yield _sse_event(
        "response.output_item.added",
        {
            "output_index": 0,
            "item": {
                "type": "message",
                "id": message_id,
                "status": "in_progress",
                "role": "assistant",
                "content": [],
            },
        },
    )

    # content_part.added
    yield _sse_event(
        "response.content_part.added",
        {
            "item_id": request_id,
            "output_index": 0,
            "content_index": 0,
            "part": {"type": "output_text", "text": "", "annotations": []},
        },
    )

    # text deltas
    for i in range(0, len(response_text), chunk_size):
        delta = response_text[i : i + chunk_size]
        yield _sse_event(
            "response.output_text.delta",
            {
                "item_id": request_id,
                "output_index": 0,
                "content_index": 0,
                "delta": delta,
            },
        )
        await asyncio.sleep(0)

    # text done
    yield _sse_event(
        "response.output_text.done",
        {
            "item_id": request_id,
            "output_index": 0,
            "content_index": 0,
            "text": response_text,
        },
    )

    # response.completed
    output_tokens = estimate_tokens(response_text)
    yield _sse_event(
        "response.completed",
        {
            "response": {
                "id": request_id,
                "object": "response",
                "created_at": created_at,
                "model": model,
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "id": message_id,
                        "status": "completed",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": response_text, "annotations": []}],
                    }
                ],
                "usage": {
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "total_tokens": input_tokens + output_tokens,
                },
            }
        },
    )


def _sse_event(event_type: str, data: dict[str, Any]) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"
