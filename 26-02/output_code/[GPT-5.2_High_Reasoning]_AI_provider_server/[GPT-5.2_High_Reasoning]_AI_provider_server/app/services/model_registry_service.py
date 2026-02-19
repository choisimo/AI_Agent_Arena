from __future__ import annotations

from typing import Any

from app.domain.model_info import ModelInfo
from app.domain.provider_config import ProviderConfig
from app.services.models_dev_repository import ModelsDevRepository
from app.utils.errors import ModelNotFoundError


class ModelRegistryService:
    def __init__(self, models_dev_repo: ModelsDevRepository):
        self._models_dev_repo = models_dev_repo
        self._models: dict[str, ModelInfo] = {}

    async def refresh_from_models_dev(self, providers: list[ProviderConfig], force: bool = False) -> None:
        needs_models_dev = any(
            p.enabled and p.model_discovery.type == "models_dev" for p in providers
        )
        data: dict[str, Any] = {}
        if needs_models_dev:
            data = await self._models_dev_repo.get(force=force)

        models: dict[str, ModelInfo] = {}

        for p in providers:
            if not p.enabled:
                continue

            if p.model_discovery.type == "models_dev":
                provider_key = p.model_discovery.provider_key or p.id
                provider_block = data.get(provider_key, {})
                if not isinstance(provider_block, dict):
                    continue
                provider_models = provider_block.get("models", {})
                if not isinstance(provider_models, dict):
                    continue

                for model_id, model_data in provider_models.items():
                    if not isinstance(model_data, dict):
                        continue

                    status = str(model_data.get("status", "active"))

                    cost = model_data.get("cost", {})
                    input_cost = (cost.get("input", 0) or 0) if isinstance(cost, dict) else 0
                    output_cost = (cost.get("output", 0) or 0) if isinstance(cost, dict) else 0
                    is_free = input_cost == 0

                    if p.model_discovery.allow_free_only and not is_free:
                        continue

                    limit = model_data.get("limit", {})
                    context_length = None
                    if isinstance(limit, dict):
                        context_length = limit.get("context")

                    modalities = model_data.get("modalities", {})
                    capabilities: dict[str, bool] = {}
                    if isinstance(modalities, dict):
                        inputs = modalities.get("input", [])
                        if isinstance(inputs, list):
                            capabilities["text"] = "text" in inputs
                            capabilities["vision"] = "image" in inputs
                            capabilities["audio"] = "audio" in inputs

                    capabilities["tool_call"] = bool(model_data.get("tool_call", False))
                    capabilities["reasoning"] = bool(model_data.get("reasoning", False))

                    m = ModelInfo(
                        provider_id=p.id,
                        model_id=str(model_id),
                        name=str(model_data.get("name", model_id)),
                        status=status,
                        context_length=context_length,
                        capabilities=capabilities,
                        is_free=is_free,
                        input_cost=float(input_cost) if input_cost is not None else None,
                        output_cost=float(output_cost) if output_cost is not None else None,
                        raw=model_data,
                    )
                    models[m.id] = m

            if p.model_discovery.type == "static":
                for model_id, model_data in (p.model_discovery.static_models or {}).items():
                    if not isinstance(model_data, dict):
                        model_data = {"name": str(model_data)}

                    status = str(model_data.get("status", "active"))
                    m = ModelInfo(
                        provider_id=p.id,
                        model_id=str(model_id),
                        name=str(model_data.get("name", model_id)),
                        status=status,
                        context_length=model_data.get("context_length"),
                        capabilities=dict(model_data.get("capabilities") or {}),
                        is_free=model_data.get("is_free"),
                        input_cost=model_data.get("input_cost"),
                        output_cost=model_data.get("output_cost"),
                        raw=model_data,
                    )
                    models[m.id] = m

        self._models = models

    def list_models(self, include_deprecated: bool = False) -> list[ModelInfo]:
        if include_deprecated:
            return list(self._models.values())
        return [m for m in self._models.values() if m.status != "deprecated"]

    def get_model(self, model: str) -> ModelInfo:
        if "/" not in model:
            raise ModelNotFoundError(f"Model '{model}' not found")
        m = self._models.get(model)
        if not m:
            raise ModelNotFoundError(f"Model '{model}' not found")
        return m

    def resolve_model(self, model: str) -> ModelInfo:
        if "/" in model:
            return self.get_model(model)

        matches = [m for m in self._models.values() if m.model_id == model and m.status != "deprecated"]
        if not matches:
            raise ModelNotFoundError(f"Model '{model}' not found")
        if len(matches) == 1:
            return matches[0]
        provider_ids = ", ".join(sorted({m.provider_id for m in matches}))
        raise ModelNotFoundError(f"Model '{model}' is ambiguous. Use provider prefix. Candidates: {provider_ids}")
