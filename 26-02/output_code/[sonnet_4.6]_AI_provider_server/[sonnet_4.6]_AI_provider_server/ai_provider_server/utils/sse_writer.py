"""Server-Sent Events (SSE) writer utilities."""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncGenerator
from typing import Any

from fastapi.responses import StreamingResponse


class SSEWriter:
    """
    Builds SSE-formatted event strings and provides helpers for
    OpenAI-compatible streaming responses.
    """

    @staticmethod
    def event(event_type: str, data: Any, event_id: str | None = None) -> str:
        parts = []
        if event_id:
            parts.append(f"id: {event_id}")
        parts.append(f"event: {event_type}")
        parts.append(f"data: {json.dumps(data, ensure_ascii=False)}")
        parts.append("")
        parts.append("")
        return "\n".join(parts)

    @staticmethod
    def heartbeat() -> str:
        return ": ping\n\n"

    @staticmethod
    def done() -> str:
        return "data: [DONE]\n\n"

    @staticmethod
    def openai_chunk(
        text: str,
        model: str,
        completion_id: str | None = None,
        finish_reason: str | None = None,
    ) -> str:
        cid = completion_id or f"chatcmpl-{uuid.uuid4().hex[:12]}"
        chunk = {
            "id": cid,
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "delta": {"content": text} if text else {},
                    "finish_reason": finish_reason,
                }
            ],
        }
        return f"data: {json.dumps(chunk)}\n\n"

    @classmethod
    async def stream_text(
        cls,
        text: str,
        model: str,
        chunk_size: int = 20,
        completion_id: str | None = None,
    ) -> AsyncGenerator[str, None]:
        """Yield OpenAI-compatible SSE chunks for a full text response."""
        cid = completion_id or f"chatcmpl-{uuid.uuid4().hex[:12]}"
        for i in range(0, len(text), chunk_size):
            chunk = text[i : i + chunk_size]
            yield cls.openai_chunk(chunk, model, cid)
            await asyncio.sleep(0)
        yield cls.openai_chunk("", model, cid, finish_reason="stop")
        yield cls.done()

    @staticmethod
    def setup_sse_headers() -> dict[str, str]:
        return {
            "Content-Type": "text/event-stream",
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
