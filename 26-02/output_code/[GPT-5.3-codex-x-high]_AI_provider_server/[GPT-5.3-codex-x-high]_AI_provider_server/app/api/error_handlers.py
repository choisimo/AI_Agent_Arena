from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.domain.errors import (
    AmbiguousModelError,
    DeprecatedModelError,
    DomainError,
    ModelNotFoundError,
    ProviderAuthError,
    ProviderRequestError,
    RegistryError,
    TopologyConflictError,
    VectorBackendError,
)

logger = logging.getLogger(__name__)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ModelNotFoundError)
    async def _handle_model_not_found(_: Request, exc: ModelNotFoundError):
        return JSONResponse(status_code=404, content={"error": str(exc), "type": "ModelNotFoundError"})

    @app.exception_handler(DeprecatedModelError)
    async def _handle_deprecated_model(_: Request, exc: DeprecatedModelError):
        return JSONResponse(status_code=400, content={"error": str(exc), "type": "DeprecatedModelError"})

    @app.exception_handler(AmbiguousModelError)
    async def _handle_ambiguous_model(_: Request, exc: AmbiguousModelError):
        return JSONResponse(status_code=409, content={"error": str(exc), "type": "AmbiguousModelError"})

    @app.exception_handler(ProviderAuthError)
    async def _handle_provider_auth(_: Request, exc: ProviderAuthError):
        return JSONResponse(status_code=401, content={"error": str(exc), "type": "ProviderAuthError"})

    @app.exception_handler(ProviderRequestError)
    async def _handle_provider_request(_: Request, exc: ProviderRequestError):
        status_code = 502
        if exc.status_code in {400, 401, 403, 404, 409, 429}:
            status_code = exc.status_code
        return JSONResponse(
            status_code=status_code,
            content={
                "error": str(exc),
                "type": "ProviderRequestError",
                "provider_id": exc.provider_id,
            },
        )

    @app.exception_handler(TopologyConflictError)
    async def _handle_topology_conflict(_: Request, exc: TopologyConflictError):
        return JSONResponse(status_code=409, content={"error": str(exc), "type": "TopologyConflictError"})

    @app.exception_handler(RegistryError)
    async def _handle_registry_error(_: Request, exc: RegistryError):
        return JSONResponse(status_code=400, content={"error": str(exc), "type": "RegistryError"})

    @app.exception_handler(VectorBackendError)
    async def _handle_vector_backend(_: Request, exc: VectorBackendError):
        return JSONResponse(status_code=503, content={"error": str(exc), "type": "VectorBackendError"})

    @app.exception_handler(DomainError)
    async def _handle_domain_error(_: Request, exc: DomainError):
        return JSONResponse(status_code=400, content={"error": str(exc), "type": exc.__class__.__name__})

    @app.exception_handler(Exception)
    async def _handle_unexpected(_: Request, exc: Exception):
        logger.exception("Unhandled application error")
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error", "type": "InternalServerError"},
        )
