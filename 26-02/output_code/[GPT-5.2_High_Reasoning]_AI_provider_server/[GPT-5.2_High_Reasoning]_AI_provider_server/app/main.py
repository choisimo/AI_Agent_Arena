from __future__ import annotations

import uvicorn
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config.settings import get_settings
from app.controllers.admin_controller import router as admin_router
from app.controllers.admin_device_code_controller import router as admin_device_code_router
from app.controllers.admin_keys_controller import router as admin_keys_router
from app.controllers.openai_controller import router as openai_router
from app.middleware.error_handlers import install_error_handlers
from app.repositories.api_key_repository import ApiKeyRepository
from app.repositories.provider_config_repository import ProviderConfigRepository
from app.repositories.secrets_repository import SecretsRepository
from app.repositories.token_repository import TokenRepository
from app.services.api_key_service import ApiKeyService
from app.services.device_code_auth_service import DeviceCodeAuthService
from app.services.http_client_service import HttpClientService
from app.services.model_registry_service import ModelRegistryService
from app.services.model_router_service import ModelRouterService
from app.services.models_dev_repository import ModelsDevRepository
from app.services.provider_manager_service import ProviderManagerService


def create_app() -> FastAPI:
    settings = get_settings()

    http_client = HttpClientService()
    providers_repo = ProviderConfigRepository(settings.providers_config_path)
    secrets_repo = SecretsRepository(settings.secrets_path)
    token_repo = TokenRepository(settings.token_store_path)
    providers = ProviderManagerService(providers_repo, secrets_repo, http_client, token_repo)
    models_dev = ModelsDevRepository(http_client)
    registry = ModelRegistryService(models_dev)
    model_router = ModelRouterService(registry, providers)
    api_key_repo = ApiKeyRepository(settings.api_keys_storage_path)
    api_key_svc = ApiKeyService(api_key_repo)
    device_code_svc = DeviceCodeAuthService(http_client, token_repo)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await registry.refresh_from_models_dev(providers.load_configs(), force=False)
        yield
        await http_client.aclose()

    app = FastAPI(title="AI Provider Server", version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    install_error_handlers(app)

    app.dependency_overrides[HttpClientService] = lambda: http_client
    app.dependency_overrides[ProviderManagerService] = lambda: providers
    app.dependency_overrides[ModelsDevRepository] = lambda: models_dev
    app.dependency_overrides[ModelRegistryService] = lambda: registry
    app.dependency_overrides[ModelRouterService] = lambda: model_router
    app.dependency_overrides[ProviderConfigRepository] = lambda: providers_repo
    app.dependency_overrides[SecretsRepository] = lambda: secrets_repo
    app.dependency_overrides[ApiKeyRepository] = lambda: api_key_repo
    app.dependency_overrides[ApiKeyService] = lambda: api_key_svc
    app.dependency_overrides[TokenRepository] = lambda: token_repo
    app.dependency_overrides[DeviceCodeAuthService] = lambda: device_code_svc

    app.include_router(openai_router, prefix="/v1", tags=["OpenAI Compatible"])
    app.include_router(admin_router, prefix="/admin", tags=["Admin"])
    app.include_router(admin_keys_router, prefix="/admin", tags=["Admin"])
    app.include_router(admin_device_code_router, prefix="/admin", tags=["Admin"])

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


if __name__ == "__main__":
    run_server()
