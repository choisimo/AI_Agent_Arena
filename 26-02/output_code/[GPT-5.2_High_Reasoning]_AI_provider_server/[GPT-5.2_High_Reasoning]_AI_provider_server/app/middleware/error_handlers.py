from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.utils.errors import AppError, AuthError, ForbiddenError, ModelDeprecatedError, ModelNotFoundError, UpstreamError


def _openai_error(message: str, err_type: str, code: str | None = None, status_code: int = 400):
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "message": message,
                "type": err_type,
                "code": code,
            }
        },
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AuthError)
    async def _auth_error(_: Request, exc: AuthError):
        return _openai_error(str(exc), "invalid_request_error", "invalid_api_key", status_code=exc.status_code)

    @app.exception_handler(ForbiddenError)
    async def _forbidden(_: Request, exc: ForbiddenError):
        return _openai_error(str(exc), "invalid_request_error", "forbidden", status_code=exc.status_code)

    @app.exception_handler(ModelNotFoundError)
    async def _model_nf(_: Request, exc: ModelNotFoundError):
        return _openai_error(str(exc), "invalid_request_error", "model_not_found", status_code=404)

    @app.exception_handler(ModelDeprecatedError)
    async def _model_dep(_: Request, exc: ModelDeprecatedError):
        return _openai_error(str(exc), "invalid_request_error", "model_deprecated", status_code=400)

    @app.exception_handler(UpstreamError)
    async def _upstream(_: Request, exc: UpstreamError):
        return _openai_error(str(exc), "server_error", "upstream_error", status_code=exc.status_code)

    @app.exception_handler(AppError)
    async def _app(_: Request, exc: AppError):
        return _openai_error(str(exc), "server_error", "internal_error", status_code=500)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        return _openai_error(str(exc), "server_error", "internal_error", status_code=500)
