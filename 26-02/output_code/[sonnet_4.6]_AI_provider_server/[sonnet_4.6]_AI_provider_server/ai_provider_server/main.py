"""
AI Provider Server - Application Factory & Entry Point.

Architecture:
  config/          - pydantic-settings, no hardcoded values
  domain/          - entities, value objects, enums, exceptions
  repository/      - abstract interfaces + JSON/in-memory implementations
  providers/       - topology-aware multi-provider connectors + chain + registry
  services/        - AI, session, auth, rate-limit, provider-resolver
  dto/             - Pydantic v2 request/response schemas
  controllers/     - FastAPI routers (chat, sessions, openai, admin, providers)
  middleware/      - auth, error handling, logging
  mcp/             - MCP server integration
  extensions/      - Vector DB, Agent Skills (optional)
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .controllers import (
    admin_router,
    chat_router,
    health_router,
    openai_router,
    providers_router,
    sessions_router,
)
from .middleware.error_handler import register_exception_handlers
from .middleware.logging import setup_logging
from .providers.factory import create_model_registry, create_provider_chain

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    settings = get_settings()
    setup_logging(settings.server.log_level, settings.server.log_format)

    logger.info("AI Provider Server starting up...")
    logger.info(f"Environment: {settings.server.debug and 'development' or 'production'}")
    logger.info(f"Provider chain: {settings.provider_topology.chain_list}")
    logger.info(f"Auth enabled: {settings.auth.auth_enabled}")
    logger.info(f"MCP enabled: {settings.mcp.enabled}")
    logger.info(f"Vector DB enabled: {settings.vector_db.enabled}")

    # Initialize provider chain (validates topology)
    chain = create_provider_chain()
    available = chain._topology.get_available()
    logger.info(f"Available providers: {[p.provider_id for p in available]}")

    # Pre-warm model registry
    registry = create_model_registry()
    try:
        await registry.refresh()
        active = registry.get_active()
        logger.info(f"Model registry loaded: {len(active)} active models")
    except Exception as exc:
        logger.warning(f"Model registry pre-warm failed (non-fatal): {exc}")

    # Initialize Vector DB if enabled
    if settings.vector_db.enabled:
        try:
            from .extensions.vector_db.factory import create_vector_store
            create_vector_store()
            logger.info("Vector DB initialized")
        except Exception as exc:
            logger.warning(f"Vector DB initialization failed: {exc}")

    yield

    # Shutdown: close all provider HTTP clients
    logger.info("AI Provider Server shutting down...")
    for provider in chain._topology._providers:
        try:
            await provider.close()
        except Exception:
            pass

    try:
        await registry.close()
    except Exception:
        pass

    logger.info("Shutdown complete.")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="AI Provider Server",
        description=(
            "Modular, extensible AI provider server with OpenAI-compatible API. "
            "Supports OpenCode, Zen, GitHub Copilot, OpenAI, Anthropic, Google, Mistral, and custom providers."
        ),
        version="1.0.0",
        docs_url="/docs" if settings.features.swagger else None,
        redoc_url="/redoc" if settings.features.swagger else None,
        openapi_url="/openapi.json" if settings.features.swagger else None,
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Exception handlers
    register_exception_handlers(app)

    # Routers
    app.include_router(health_router)
    app.include_router(chat_router)
    app.include_router(sessions_router)
    app.include_router(openai_router)
    app.include_router(admin_router)
    app.include_router(providers_router)

    # MCP endpoint
    if settings.mcp.enabled:
        _register_mcp(app, settings)

    return app


def _register_mcp(app: FastAPI, settings: Any) -> None:
    """Register MCP HTTP endpoint if mcp package is available."""
    try:
        from mcp.server.streamable_http import StreamableHTTPServerTransport

        from .mcp.server import create_mcp_server

        mcp_server_factory = create_mcp_server()

        @app.post(settings.mcp.http_path, tags=["MCP"])
        async def mcp_endpoint(request: Request) -> Any:
            try:
                server = mcp_server_factory.get_server()
                transport = StreamableHTTPServerTransport(
                    session_id_generator=None,
                    enable_json_response=True,
                )
                body = await request.json()

                async def send_response(response):
                    pass

                await server.connect(transport)
                return await transport.handle_request(request, body)
            except Exception as exc:
                logger.error(f"MCP request error: {exc}")
                return JSONResponse(
                    status_code=500,
                    content={
                        "jsonrpc": "2.0",
                        "error": {"code": -32603, "message": "Internal server error"},
                        "id": None,
                    },
                )

        logger.info(f"MCP endpoint registered at {settings.mcp.http_path}")
    except ImportError:
        logger.info(
            "MCP package not installed; MCP endpoint disabled. "
            "Install with: pip install 'ai-provider-server[mcp]'"
        )


app = create_app()


def run_server() -> None:
    settings = get_settings()
    uvicorn.run(
        "ai_provider_server.main:app",
        host=settings.server.host,
        port=settings.server.port,
        reload=settings.server.debug,
        log_level=settings.server.log_level.lower(),
    )


if __name__ == "__main__":
    run_server()
