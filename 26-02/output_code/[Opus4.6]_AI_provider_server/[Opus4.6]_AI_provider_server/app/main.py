from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.controller import (
    admin_router,
    chat_router,
    health_router,
    openai_router,
    session_router,
)
from app.extension.mcp import MCPExtension
from app.middleware.error_handler import register_error_handlers
from app.middleware.logging import RequestLoggingMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.repository.model_registry import get_model_registry
from app.repository.provider_registry import get_provider_registry
from app.service.auth_service import get_auth_service

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: startup and shutdown hooks."""
    settings = get_settings()

    # Configure logging
    logging.basicConfig(
        level=getattr(logging, settings.server.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
    )

    logger.info("Starting AI Provider Server v2.0.0")
    logger.info("Environment: %s", settings.environment)

    # Load provider registry from settings
    provider_registry = get_provider_registry()
    provider_registry.load_from_settings()

    # Initialize model registry
    model_registry = get_model_registry()
    try:
        await model_registry.refresh()
        logger.info("Model registry initialized")
    except Exception as e:
        logger.warning("Model registry initialization failed (will retry): %s", e)

    # Initialize auth service
    if settings.auth.enabled:
        auth_service = get_auth_service()
        await auth_service.initialize()
        logger.info("Auth service initialized")

    logger.info("Server: %s:%d", settings.server.host, settings.server.port)
    logger.info("Auth: %s", "ENABLED" if settings.auth.enabled else "disabled (open access)")
    logger.info("MCP: %s", f"enabled at {settings.mcp.http_path}" if settings.mcp.enabled else "disabled")
    logger.info("OpenAI API: /v1/chat/completions, /v1/responses, /v1/models")
    logger.info("Chat UI: %s", "/ui" if settings.enable_chat_ui else "disabled")
    logger.info("Vector DB: %s", settings.vector_db.provider if settings.vector_db.enabled else "disabled")
    logger.info("Server ready!")

    yield

    # Shutdown
    logger.info("Shutting down...")
    await model_registry.close()
    from app.adapter.http_client import get_http_client_manager
    await get_http_client_manager().close_all()
    logger.info("Shutdown complete")


def create_app() -> FastAPI:
    """Application factory."""
    settings = get_settings()

    app = FastAPI(
        title="AI Provider Server",
        description="Modular AI Provider Server - OpenAI-compatible backend with multi-provider support",
        version="2.0.0",
        lifespan=lifespan,
    )

    # Middleware (order matters: outermost first)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.server.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(RateLimitMiddleware)

    # Error handlers
    register_error_handlers(app)

    # Controllers (routes)
    app.include_router(health_router)
    app.include_router(openai_router)
    app.include_router(chat_router)
    app.include_router(session_router)
    app.include_router(admin_router)

    # Extensions
    if settings.mcp.enabled:
        mcp_ext = MCPExtension()
        mcp_ext.register(app)

    return app


app = create_app()


def run_server() -> None:
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.server.host,
        port=settings.server.port,
        reload=settings.server.debug,
        workers=settings.server.workers if not settings.server.debug else 1,
        log_level=settings.server.log_level,
    )


if __name__ == "__main__":
    run_server()
