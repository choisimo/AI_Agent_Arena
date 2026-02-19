"""Chat controller: /chat endpoint with SSE streaming support."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ..domain.entities import Job
from ..domain.enums import JobStatus
from ..dto.chat import ChatRequest
from ..middleware.auth import require_api_key
from ..providers.factory import create_provider_chain
from ..repository.factory import create_job_repository
from ..services.ai_service import get_ai_service
from ..services.session_service import get_session_service
from ..utils.response import ok
from ..utils.sse_writer import SSEWriter

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Chat"])


@router.post("/chat")
async def chat(
    request: Request,
    body: ChatRequest,
    api_key=Depends(require_api_key),
) -> Any:
    session_id = (
        body.session_id
        or request.headers.get("x-session-id")
        or request.query_params.get("sessionId")
    )

    ai_service = get_ai_service()

    if body.stream:
        return StreamingResponse(
            _stream_chat(body, session_id),
            media_type="text/event-stream",
            headers=SSEWriter.setup_sse_headers(),
        )

    result = await ai_service.chat(
        message=body.message,
        session_id=session_id,
        title=body.title,
        system_prompt=body.system_prompt,
    )
    return JSONResponse(ok(result.to_dict()))


async def _stream_chat(body: ChatRequest, session_id: str | None):
    """Async generator for SSE streaming chat."""
    job_repo = create_job_repository()
    ai_service = get_ai_service()
    session_service = get_session_service()

    resolution = await session_service.resolve(
        session_id=session_id,
        title=body.title,
        create_if_invalid=True,
    )

    job = Job(
        type="chat",
        session_id=resolution.session_id,
        payload={"message": body.message},
    )
    job_repo.create(job)

    yield SSEWriter.event("connected", {
        "jobId": job.id,
        "sessionId": resolution.session_id,
        "sessionCreated": resolution.is_new,
    })

    async def _run():
        try:
            job_repo.update_status(job.id, JobStatus.RUNNING)
            job.add_progress("started", "Processing request...", 10)
            job.add_progress("ai_processing", "Generating response...", 30)

            result = await ai_service.chat(
                message=body.message,
                session_id=resolution.session_id,
                title=body.title,
                system_prompt=body.system_prompt,
                create_session_if_invalid=False,
            )

            job.add_progress("response_ready", "Response generated", 80)

            text = result.response_text
            chunk_size = 50
            for i in range(0, len(text), chunk_size):
                job.add_delta(text[i:i + chunk_size])
                await asyncio.sleep(0)

            job_repo.complete(job.id, result.to_dict())
        except Exception as exc:
            logger.error(f"Streaming chat job {job.id} failed: {exc}")
            job_repo.fail(job.id, str(exc))

    task = asyncio.create_task(_run())

    queue: asyncio.Queue = asyncio.Queue()

    def _on_event(event: dict):
        queue.put_nowait(event)

    unsub = job.subscribe(_on_event)

    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=15.0)
                yield SSEWriter.event(event["type"], event["data"], str(event["id"]))
                if event["type"] in ("done", "error"):
                    yield SSEWriter.event("stream_end", {
                        "status": "completed" if event["type"] == "done" else "failed"
                    })
                    break
            except asyncio.TimeoutError:
                yield SSEWriter.heartbeat()
                if task.done():
                    break
    finally:
        unsub()
        if not task.done():
            task.cancel()
