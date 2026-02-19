import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.config import get_settings, get_provider_configs
from src.controller import admin_controller, openai_controller
from src.domain.provider import ProviderRegistry
from src.service import ModelService, ProviderService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

_registry: ProviderRegistry | None = None
_provider_service: ProviderService | None = None
_model_service: ModelService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _registry, _provider_service, _model_service
    
    settings = get_settings()
    _registry = ProviderRegistry()
    _provider_service = ProviderService(_registry)
    _model_service = ModelService(_registry)
    
    configs = get_provider_configs()
    await _provider_service.initialize_providers(configs)
    await _model_service.refresh_models()
    
    openai_controller.init_routes(_provider_service, _model_service)
    admin_controller.init_routes(_provider_service, _model_service)
    
    logger.info(f"Application started with {len(configs)} providers")
    
    yield
    
    await _provider_service.close_providers()
    logger.info("Application shutdown complete")


def create_app() -> FastAPI:
    settings = get_settings()
    
    app = FastAPI(
        title=settings.app_name,
        description="AI Provider Server - OpenAI Compatible API",
        version=settings.app_version,
        lifespan=lifespan,
    )
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=settings.cors_allow_methods,
        allow_headers=settings.cors_allow_headers,
    )
    
    app.include_router(openai_controller.router, prefix="/v1", tags=["OpenAI Compatible"])
    app.include_router(admin_controller.router, prefix="/admin", tags=["Admin"])
    
    return app


app = create_app()


def run_server():
    settings = get_settings()
    import uvicorn
    uvicorn.run(
        "src.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )


if __name__ == "__main__":
    run_server()
