from __future__ import annotations

from app.domain.model_info import ModelInfo
from app.services.model_registry_service import ModelRegistryService
from app.services.provider_manager_service import ProviderManagerService
from app.utils.errors import ModelDeprecatedError, ModelNotFoundError


class ModelRouterService:
    def __init__(self, registry: ModelRegistryService, providers: ProviderManagerService):
        self._registry = registry
        self._providers = providers

    async def resolve(self, requested_model: str | None) -> ModelInfo:
        if requested_model is None or str(requested_model).strip() == "":
            return await self.get_default_model()

        model = self._registry.resolve_model(str(requested_model).strip())
        if model.status == "deprecated":
            raise ModelDeprecatedError(f"Model '{requested_model}' is deprecated")
        return model

    async def get_default_model(self) -> ModelInfo:
        models = self._registry.list_models(include_deprecated=False)
        if not models:
            raise ModelNotFoundError("No models available")

        order = self._providers.get_default_provider_order()
        if order:
            by_provider: dict[str, list[ModelInfo]] = {}
            for m in models:
                by_provider.setdefault(m.provider_id, []).append(m)

            for pid in order:
                candidates = by_provider.get(pid) or []
                if candidates:
                    candidates.sort(key=lambda x: x.model_id)
                    return candidates[0]

        models.sort(key=lambda x: x.id)
        return models[0]
