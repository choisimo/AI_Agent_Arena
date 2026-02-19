from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.error_handlers import install_error_handlers
from app.api.router import api_router
from app.config.settings import Settings, get_settings
from app.container import AppContainer


def _configure_logging(level: str) -> None:
    root_logger = logging.getLogger()
    if root_logger.handlers:
        root_logger.setLevel(level)
        return
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    container = AppContainer(settings=settings)
    app.state.container = container
    await container.startup()
    try:
        yield
    finally:
        await container.shutdown()


def create_app() -> FastAPI:
    settings: Settings = get_settings()
    _configure_logging(settings.log_level)

    app = FastAPI(
        title="AI Provider Server",
        description=(
            "Modular provider gateway with OpenAI-compatible API, "
            "MCP hooks, agent skills, integration relays, and vector backends"
        ),
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)
    install_error_handlers(app)

    @app.get("/", tags=["Meta"])
    async def root() -> dict[str, str]:
        return {
            "service": "ai-provider-server",
            "status": "ok",
            "docs": "/docs",
        }

    return app


app = create_app()


def run_server() -> None:
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )
