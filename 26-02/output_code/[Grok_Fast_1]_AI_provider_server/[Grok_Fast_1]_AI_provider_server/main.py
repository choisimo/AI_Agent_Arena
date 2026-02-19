"""
AI Provider Server - Main Entry Point
OpenAI-compatible backend with provider management, MCP support, and extensibility.
"""

import asyncio
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from config.settings import get_settings
from controllers.health_controller import router as health_router
from controllers.chat_controller import router as chat_router
from controllers.models_controller import router as models_router
from controllers.sessions_controller import router as sessions_router
from controllers.mcp_controller import router as mcp_router
from controllers.admin_controller import router as admin_router
from utils.middleware import (
    extract_session_id,
    request_logger,
    async_handler,
    not_found_handler,
    openai_error_handler,
)
from services.lifecycle_service import LifecycleService


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup and shutdown."""
    settings = get_settings()

    # Startup
    lifecycle = LifecycleService()
    await lifecycle.startup()

    print(f"[STARTUP] AI Provider Server starting on port {settings.port}")
    print(f"[STARTUP] Environment: {settings.environment}")
    print(f"[STARTUP] Redis: {'enabled' if settings.redis_enabled else 'disabled'}")
    print(f"[STARTUP] Vector DB: {'enabled' if settings.vector_db_enabled else 'disabled'}")
    print(f"[STARTUP] MCP: {'enabled' if settings.mcp_enabled else 'disabled'}")
    print(f"[STARTUP] Providers: {', '.join(settings.providers.keys())}")
    print("[STARTUP] Server ready!")

    yield

    # Shutdown
    await lifecycle.shutdown()
    print("[SHUTDOWN] Server shutdown complete")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="AI Provider Server",
        description="OpenAI-compatible backend with provider management and MCP support",
        version="1.0.0",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Custom middleware
    app.middleware("http")(extract_session_id)
    app.middleware("http")(request_logger)
    app.middleware("http")(async_handler)

    # Exception handlers
    app.add_exception_handler(404, not_found_handler)
    app.add_exception_handler(Exception, openai_error_handler)

    # Include routers
    app.include_router(health_router, prefix="/health", tags=["health"])
    app.include_router(chat_router, prefix="/chat", tags=["chat"])
    app.include_router(models_router, prefix="/v1", tags=["models"])
    app.include_router(sessions_router, prefix="/sessions", tags=["sessions"])
    app.include_router(mcp_router, prefix="/mcp", tags=["mcp"])
    app.include_router(admin_router, prefix="/admin", tags=["admin"])

    # OpenAI-compatible endpoints
    from controllers.openai_controller import router as openai_router
    app.include_router(openai_router, prefix="/v1", tags=["openai"])

    return app


def main():
    """Main entry point."""
    settings = get_settings()

    app = create_app()

    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level="info",
    )


if __name__ == "__main__":
    main()
