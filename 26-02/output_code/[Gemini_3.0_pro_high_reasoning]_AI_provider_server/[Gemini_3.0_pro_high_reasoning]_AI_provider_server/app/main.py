from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import get_settings, setup_logging
from app.controllers import openai_controller, admin_controller
from app.services.provider_registry import registry
from app.models.domain import ProviderConfig
import os

def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging()

    app = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.VERSION,
        openapi_url=f"{settings.API_V1_STR}/openapi.json"
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routes
    app.include_router(openai_controller.router, prefix="/v1", tags=["OpenAI Compatible"])
    app.include_router(admin_controller.router, prefix="/admin", tags=["Admin"])

    # Startup event to load providers from env
    @app.on_event("startup")
    async def startup_event():
        # Initialize Model Manager Background Task
        import asyncio
        from app.services.model_manager import model_manager
        asyncio.create_task(model_manager.start_periodic_refresh())

        # Load default provider from environment variables via Settings or OS
        # Using direct OS env here for simplicity in this factory, but could be moved to config
        openai_key = os.getenv("OPENAI_API_KEY")
        if openai_key:
            registry.register_provider(ProviderConfig(
                provider_id="openai",
                api_key=openai_key,
                enabled=True
            ))
            print("Default OpenAI provider registered.")
        else:
            print("No default OpenAI API key found in environment.")

    return app

app = create_app()
