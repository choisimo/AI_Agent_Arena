"""
Main Application Entry Point

FastAPI application with:
- OpenAI-compatible API endpoints
- Admin endpoints
- CORS support
- Graceful startup/shutdown
- Extension modules (MCP, Agent, Vector DB)
"""

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn

from app.config.settings import get_config, reload_config
from app.repository import init_repositories, close_repositories
from app.service.provider_service import init_provider_service, shutdown_provider_service


# Import controllers
from app.controller import openai_controller, admin_controller


# Import extension modules (optional)
try:
    from app.extension.mcp.server import init_mcp, shutdown_mcp
    MCP_AVAILABLE = True
except ImportError:
    MCP_AVAILABLE = False

try:
    from app.extension.agent.skills import init_agent, shutdown_agent
    AGENT_AVAILABLE = True
except ImportError:
    AGENT_AVAILABLE = False

try:
    from app.extension.vector_db.client import init_vector_db, shutdown_vector_db
    VECTOR_DB_AVAILABLE = True
except ImportError:
    VECTOR_DB_AVAILABLE = False


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """
    Application lifespan manager
    Handles startup and shutdown sequences
    """
    # Startup
    print("🚀 Starting AI Provider Server...")
    
    try:
        # Initialize repositories
        print("📦 Initializing repositories...")
        await init_repositories()
        
        # Initialize provider service
        print("🔌 Initializing provider service...")
        await init_provider_service()
        
        # Initialize MCP (if enabled and available)
        config = get_config()
        if MCP_AVAILABLE and config.mcp.enabled:
            print("🤖 Initializing MCP...")
            await init_mcp(app)
        
        # Initialize Agent (if enabled and available)
        if AGENT_AVAILABLE and config.agent.enabled:
            print("🎯 Initializing Agent skills...")
            await init_agent()
        
        # Initialize Vector DB (if enabled and available)
        if VECTOR_DB_AVAILABLE and config.vector_db.enabled:
            print("🗄️ Initializing Vector DB...")
            await init_vector_db()
        
        print("✅ Server startup complete!")
    
    except Exception as e:
        print(f"❌ Startup failed: {e}")
        raise
    
    yield  # Application runs here
    
    # Shutdown
    print("🛑 Shutting down AI Provider Server...")
    
    try:
        # Shutdown Vector DB
        if VECTOR_DB_AVAILABLE and config.vector_db.enabled:
            print("🗄️ Shutting down Vector DB...")
            await shutdown_vector_db()
        
        # Shutdown Agent
        if AGENT_AVAILABLE and config.agent.enabled:
            print("🎯 Shutting down Agent...")
            await shutdown_agent()
        
        # Shutdown MCP
        if MCP_AVAILABLE and config.mcp.enabled:
            print("🤖 Shutting down MCP...")
            await shutdown_mcp()
        
        # Shutdown provider service
        print("🔌 Shutting down provider service...")
        await shutdown_provider_service()
        
        # Close repositories
        print("📦 Closing repositories...")
        await close_repositories()
        
        print("👋 Server shutdown complete!")
    
    except Exception as e:
        print(f"❌ Shutdown error: {e}")


def create_app() -> FastAPI:
    """
    Create and configure FastAPI application
    """
    config = get_config()
    
    app = FastAPI(
        title="AI Provider Server",
        description="OpenAI-compatible API server with multi-provider support, auto-updating models, and extensible architecture",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    
    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Include routers
    app.include_router(openai_controller.router)
    app.include_router(admin_controller.router)
    
    # Exception handlers
    @app.exception_handler(Exception)
    async def global_exception_handler(request, exc):
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "message": str(exc),
                    "type": "internal_error",
                }
            }
        )
    
    # Root endpoint
    @app.get("/")
    async def root():
        return {
            "name": "AI Provider Server",
            "version": "1.0.0",
            "description": "OpenAI-compatible API server with multi-provider support",
            "endpoints": {
                "docs": "/docs",
                "health": "/admin/health",
                "models": "/v1/models",
                "chat": "/v1/chat/completions",
                "admin": "/admin",
            }
        }
    
    return app


# Create application instance
app = create_app()


def run_server():
    """
    Run the server using uvicorn
    """
    config = get_config()
    
    uvicorn.run(
        "app.main:app",
        host=config.server.host,
        port=config.server.port,
        reload=config.server.reload,
        workers=config.server.workers if not config.server.reload else 1,
        log_level="info" if not config.server.debug else "debug",
    )


if __name__ == "__main__":
    run_server()
