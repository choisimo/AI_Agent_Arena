"""Main application entry point."""

import asyncio
from contextlib import asynccontextmanager

import structlog
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config.settings import get_settings
from app.controller import admin_router, chat_router, session_router
from app.providers.registry import get_provider_registry
from app.service.model_registry import get_model_registry

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer() if get_settings().logging.format == "text"
        else structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(
        getattr(structlog.stdlib, get_settings().logging.level, structlog.stdlib.INFO)
    ),
)

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    logger.info("Starting AI Provider Server")
    
    # Initialize model registry
    registry = get_model_registry()
    await registry.initialize()
    logger.info("Model registry initialized")
    
    # Discover providers
    provider_registry = get_provider_registry()
    provider_registry.discover_providers()
    logger.info("Providers discovered", providers=list(provider_registry._provider_classes.keys()))
    
    yield
    
    # Cleanup
    logger.info("Shutting down AI Provider Server")
    await registry.close()
    await provider_registry.close_all()
    logger.info("Cleanup complete")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    
    app = FastAPI(
        title="AI Provider Server",
        description="Modular AI Provider Server with OpenAI-compatible API",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.server.debug else None,
        redoc_url="/redoc" if settings.server.debug else None,
    )
    
    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Include routers
    app.include_router(chat_router, prefix="/v1")
    app.include_router(session_router, prefix="/api")
    app.include_router(admin_router)
    
    return app


app = create_app()


def run_server():
    """Run the server."""
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.server.host,
        port=settings.server.port,
        reload=settings.server.debug,
        workers=settings.server.workers,
    )


if __name__ == "__main__":
    run_server()
