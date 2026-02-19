from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.domain.exceptions import AppError, RateLimitError

logger = logging.getLogger(__name__)


def register_error_handlers(app: FastAPI) -> None:
    """Register global exception handlers on the FastAPI app."""

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        headers: dict[str, str] = {}
        if isinstance(exc, RateLimitError):
            headers["Retry-After"] = str(exc.retry_after)

        # Map to OpenAI-style error for /v1 routes
        if request.url.path.startswith("/v1"):
            return _openai_error_response(exc, headers)

        return JSONResponse(
            status_code=exc.status_code,
            content=exc.to_dict(),
            headers=headers or None,
        )

    @app.exception_handler(Exception)
    async def generic_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception: %s", exc)

        if request.url.path.startswith("/v1"):
            return JSONResponse(
                status_code=500,
                content={
                    "error": {
                        "message": "Internal server error",
                        "type": "server_error",
                        "code": "internal_error",
                    }
                },
            )

        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error", "code": "InternalError"},
        )


def _openai_error_response(exc: AppError, headers: dict[str, str]) -> JSONResponse:
    """Format error in OpenAI API style."""
    error_type_map: dict[int, str] = {
        400: "invalid_request_error",
        401: "authentication_error",
        403: "permission_error",
        404: "not_found_error",
        429: "rate_limit_error",
        500: "server_error",
        502: "upstream_error",
        503: "service_unavailable",
    }
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "message": str(exc),
                "type": error_type_map.get(exc.status_code, "server_error"),
                "code": type(exc).__name__,
            }
        },
        headers=headers or None,
    )
