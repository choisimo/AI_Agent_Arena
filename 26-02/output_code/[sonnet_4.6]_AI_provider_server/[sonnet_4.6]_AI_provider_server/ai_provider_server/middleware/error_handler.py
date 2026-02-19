"""Centralized exception handlers for FastAPI."""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from ..domain.exceptions import (
    AllProvidersFailedError,
    AppError,
    AuthError,
    ConnectionError,
    ContextLengthError,
    EmptyResponseError,
    ModelDeprecatedError,
    ModelNotFoundError,
    NotFoundError,
    RateLimitError,
    TimeoutError,
    UpstreamError,
    ValidationError as DomainValidationError,
)

logger = logging.getLogger(__name__)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AuthError)
    async def auth_error_handler(request: Request, exc: AuthError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.message, "code": "AuthError"},
        )

    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"error": exc.message, "code": "NotFound"},
        )

    @app.exception_handler(RateLimitError)
    async def rate_limit_handler(request: Request, exc: RateLimitError) -> JSONResponse:
        return JSONResponse(
            status_code=429,
            headers={"Retry-After": str(exc.retry_after)},
            content={
                "error": exc.message,
                "code": "RateLimitError",
                "retry_after": exc.retry_after,
            },
        )

    @app.exception_handler(TimeoutError)
    async def timeout_handler(request: Request, exc: TimeoutError) -> JSONResponse:
        return JSONResponse(
            status_code=504,
            content={"error": exc.message, "code": "TimeoutError"},
        )

    @app.exception_handler(ConnectionError)
    async def connection_error_handler(request: Request, exc: ConnectionError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"error": exc.message, "code": "ConnectionError"},
        )

    @app.exception_handler(EmptyResponseError)
    async def empty_response_handler(request: Request, exc: EmptyResponseError) -> JSONResponse:
        return JSONResponse(
            status_code=502,
            content={"error": exc.message, "code": "EmptyResponseError"},
        )

    @app.exception_handler(AllProvidersFailedError)
    async def all_providers_failed_handler(
        request: Request, exc: AllProvidersFailedError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={
                "error": exc.message,
                "code": "AllProvidersFailedError",
                "attempts": exc.attempts,
            },
        )

    @app.exception_handler(ModelDeprecatedError)
    async def model_deprecated_handler(
        request: Request, exc: ModelDeprecatedError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=410,
            content={
                "error": exc.message,
                "code": "ModelDeprecatedError",
                "replacement": exc.replacement,
            },
        )

    @app.exception_handler(ModelNotFoundError)
    async def model_not_found_handler(
        request: Request, exc: ModelNotFoundError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"error": exc.message, "code": "ModelNotFoundError"},
        )

    @app.exception_handler(ContextLengthError)
    async def context_length_handler(
        request: Request, exc: ContextLengthError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": exc.message, "code": "ContextLengthError"},
        )

    @app.exception_handler(DomainValidationError)
    async def domain_validation_handler(
        request: Request, exc: DomainValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": exc.message, "code": "ValidationError", "field": exc.field},
        )

    @app.exception_handler(UpstreamError)
    async def upstream_error_handler(request: Request, exc: UpstreamError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.message, "code": "UpstreamError"},
        )

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        logger.error(f"AppError: {exc.message}", exc_info=exc)
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.message, "code": type(exc).__name__},
        )

    @app.exception_handler(ValidationError)
    async def pydantic_validation_handler(
        request: Request, exc: ValidationError
    ) -> JSONResponse:
        errors = exc.errors()
        return JSONResponse(
            status_code=422,
            content={
                "error": "Request validation failed",
                "code": "ValidationError",
                "details": errors,
            },
        )

    @app.exception_handler(Exception)
    async def generic_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(f"Unhandled exception: {exc}")
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error", "code": "InternalError"},
        )
