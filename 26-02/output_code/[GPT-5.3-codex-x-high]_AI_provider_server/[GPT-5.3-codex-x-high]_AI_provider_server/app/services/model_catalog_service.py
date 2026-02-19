from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from app.config.settings import Settings
from app.domain.errors import (
    AmbiguousModelError,
    DeprecatedModelError,
    ModelNotFoundError,
    ProviderRequestError,
)
from app.domain.models import (
    ModelCatalogSnapshot,
    ProviderConnectionConfig,
    ProviderModel,
)
from app.infrastructure.http.provider_http_client import ProviderHttpClient
from app.repositories.model_catalog_repository import ModelCatalogRepository
from app.services.provider_auth_service import ProviderAuthService
from app.services.provider_registry_service import ProviderRegistryService

logger = logging.getLogger(__name__)


class ModelCatalogService:
    """Maintains fresh provider model catalog with deprecated model guarding."""

    def __init__(
        self,
        settings: Settings,
        model_catalog_repository: ModelCatalogRepository,
        provider_registry_service: ProviderRegistryService,
        provider_http_client: ProviderHttpClient,
        provider_auth_service: ProviderAuthService,
    ):
        self._settings = settings
        self._repository = model_catalog_repository
        self._provider_registry_service = provider_registry_service
        self._provider_http_client = provider_http_client
        self._provider_auth_service = provider_auth_service
        self._refresh_lock = asyncio.Lock()

    async def refresh(self, force: bool = False) -> ModelCatalogSnapshot:
        current = await self._repository.get_snapshot()
        if not force and self._is_fresh(current) and current.models:
            return current

        async with self._refresh_lock:
            current = await self._repository.get_snapshot()
            if not force and self._is_fresh(current) and current.models:
                return current

            snapshot = await self._build_snapshot()
            await self._repository.update_snapshot(snapshot)
            return snapshot

    async def get_snapshot(self) -> ModelCatalogSnapshot:
        return await self.refresh(force=False)

    async def list_models(self, include_deprecated: bool | None = None) -> list[ProviderModel]:
        snapshot = await self.refresh(force=False)

        if include_deprecated is None:
            include_deprecated = self._settings.allow_deprecated_models

        raw_models = (
            snapshot.all_models()
            if include_deprecated
            else snapshot.active_models(include_deprecated=False)
        )

        return sorted(raw_models.values(), key=lambda model: model.full_id)

    async def resolve_model(self, requested_model: str | None) -> ProviderModel:
        snapshot = await self.refresh(force=False)

        candidate: ProviderModel | None = None
        if requested_model and requested_model.strip():
            candidate = self._resolve_explicit(requested_model.strip(), snapshot)
        else:
            candidate = self._resolve_default(snapshot)

        if self._is_deprecated(candidate) and not self._settings.allow_deprecated_models:
            raise DeprecatedModelError(
                f"Model '{candidate.full_id}' is deprecated. Choose another model."
            )

        return candidate

    async def stats(self) -> dict[str, Any]:
        snapshot = await self.refresh(force=False)
        active = snapshot.active_models(include_deprecated=False)
        deprecated = len(snapshot.models) - len(active)

        return {
            "refreshed_at": snapshot.refreshed_at,
            "total_models": len(snapshot.models),
            "active_models": len(active),
            "deprecated_models": deprecated,
            "source_errors": snapshot.source_errors,
        }

    async def _build_snapshot(self) -> ModelCatalogSnapshot:
        logger.info("Refreshing model catalog from provider registry")

        registry = self._provider_registry_service.get_registry()
        providers = self._provider_registry_service.ordered_enabled_providers(registry=registry)

        merged_models: dict[str, ProviderModel] = {}
        source_errors: dict[str, str] = {}

        for provider in providers:
            try:
                headers, query_params = self._provider_auth_service.build(
                    provider.auth,
                    extra_headers=provider.extra_headers,
                )
                payload = await self._provider_http_client.fetch_models_payload(
                    provider,
                    headers=headers,
                    query_params=query_params,
                )
                provider_models = self._parse_provider_models(provider, payload)
                merged_models.update(provider_models)
                logger.info(
                    "Loaded %s models from provider '%s'",
                    len(provider_models),
                    provider.id,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Failed to refresh models from provider '%s'", provider.id)
                source_errors[provider.id] = str(exc)

        if not merged_models and source_errors:
            message = "; ".join(f"{pid}: {msg}" for pid, msg in source_errors.items())
            raise ProviderRequestError("catalog", f"No model catalog entries could be loaded ({message})")

        return ModelCatalogSnapshot(
            refreshed_at=datetime.now(tz=UTC),
            models=merged_models,
            source_errors=source_errors,
        )

    def _resolve_explicit(
        self,
        query: str,
        snapshot: ModelCatalogSnapshot,
    ) -> ProviderModel:
        if "/" in query:
            candidate = snapshot.models.get(query)
            if candidate is None:
                raise ModelNotFoundError(f"Model '{query}' not found")
            return candidate

        exact_matches = [
            model
            for model in snapshot.models.values()
            if model.id == query or model.name == query
        ]

        if not exact_matches:
            raise ModelNotFoundError(f"Model '{query}' not found")

        if len(exact_matches) == 1:
            return exact_matches[0]

        candidates = ", ".join(sorted(model.full_id for model in exact_matches))
        raise AmbiguousModelError(
            f"Model id '{query}' is ambiguous across providers. "
            f"Use provider-qualified model id. Candidates: {candidates}"
        )

    def _resolve_default(self, snapshot: ModelCatalogSnapshot) -> ProviderModel:
        configured_default = (self._settings.default_openai_model or "").strip()
        if configured_default:
            try:
                return self._resolve_explicit(configured_default, snapshot)
            except (ModelNotFoundError, AmbiguousModelError):
                logger.warning(
                    "Configured default model '%s' was not found in current catalog",
                    configured_default,
                )

        provider_rank = self._provider_rank()

        models = sorted(
            snapshot.models.values(),
            key=lambda model: (
                provider_rank.get(model.provider_id, 10_000),
                model.id,
            ),
        )

        for model in models:
            if self._is_deprecated(model) and not self._settings.allow_deprecated_models:
                continue
            return model

        raise ModelNotFoundError("No usable model is available in model catalog")

    def _provider_rank(self) -> dict[str, int]:
        ordered = self._provider_registry_service.ordered_enabled_providers()
        return {provider.id: idx for idx, provider in enumerate(ordered)}

    def _parse_provider_models(
        self,
        provider: ProviderConnectionConfig,
        payload: dict[str, Any],
    ) -> dict[str, ProviderModel]:
        entries = self._extract_model_entries(provider, payload)
        models: dict[str, ProviderModel] = {}

        for candidate_id, raw in entries:
            model = self._build_model(provider, candidate_id, raw)
            if model is None:
                continue
            models[model.full_id] = model

        return models

    def _extract_model_entries(
        self,
        provider: ProviderConnectionConfig,
        payload: dict[str, Any],
    ) -> list[tuple[str | None, dict[str, Any]]]:
        entries: list[tuple[str | None, dict[str, Any]]] = []

        data_field = payload.get("data")
        if isinstance(data_field, list):
            for item in data_field:
                if isinstance(item, dict):
                    entries.append((self._safe_str(item.get("id")), item))

        provider_node = payload.get(provider.id)
        if isinstance(provider_node, dict):
            entries.extend(self._extract_from_models_field(provider_node.get("models")))

        source_key = provider.models_source.provider_key
        if source_key:
            keyed_node = payload.get(source_key)
            if isinstance(keyed_node, dict):
                entries.extend(self._extract_from_models_field(keyed_node.get("models")))

        entries.extend(self._extract_from_models_field(payload.get("models")))

        if not entries:
            reserved = {"object", "data", "models", "providers", "status", "version"}
            for key, value in payload.items():
                if key in reserved:
                    continue
                if isinstance(value, dict):
                    entries.append((key, value))

        return entries

    @staticmethod
    def _extract_from_models_field(models_field: Any) -> list[tuple[str | None, dict[str, Any]]]:
        entries: list[tuple[str | None, dict[str, Any]]] = []

        if isinstance(models_field, dict):
            for key, value in models_field.items():
                if not isinstance(value, dict):
                    continue
                model_id = value.get("id") if isinstance(value.get("id"), str) else key
                entries.append((model_id, value))
            return entries

        if isinstance(models_field, list):
            for item in models_field:
                if not isinstance(item, dict):
                    continue
                entries.append((item.get("id") if isinstance(item.get("id"), str) else None, item))

        return entries

    def _build_model(
        self,
        provider: ProviderConnectionConfig,
        candidate_id: str | None,
        raw: dict[str, Any],
    ) -> ProviderModel | None:
        model_id = self._safe_str(raw.get("id")) or (candidate_id or "").strip()
        if not model_id:
            return None

        status = self._safe_str(raw.get("status"), default="active").lower()
        deprecated = bool(raw.get("deprecated")) or status == "deprecated"
        input_cost, output_cost = self._extract_cost(raw)

        return ProviderModel(
            id=model_id,
            provider_id=provider.id,
            name=self._safe_str(raw.get("name"), default=model_id),
            status=status,
            deprecated=deprecated,
            context_length=self._extract_context_length(raw),
            input_cost=input_cost,
            output_cost=output_cost,
            capabilities=self._extract_capabilities(raw),
            raw=raw,
        )

    @staticmethod
    def _extract_context_length(raw: dict[str, Any]) -> int | None:
        candidates = [
            raw.get("context_length"),
            raw.get("context_window"),
            raw.get("max_context_tokens"),
        ]

        limit = raw.get("limit")
        if isinstance(limit, dict):
            candidates.append(limit.get("context"))

        for candidate in candidates:
            if isinstance(candidate, int) and candidate > 0:
                return candidate
            if isinstance(candidate, str) and candidate.isdigit():
                return int(candidate)
        return None

    @staticmethod
    def _extract_cost(raw: dict[str, Any]) -> tuple[float | None, float | None]:
        cost = raw.get("cost")
        if isinstance(cost, dict):
            input_cost = ModelCatalogService._to_float(cost.get("input"))
            output_cost = ModelCatalogService._to_float(cost.get("output"))
            return input_cost, output_cost

        pricing = raw.get("pricing")
        if isinstance(pricing, dict):
            input_cost = ModelCatalogService._to_float(pricing.get("input"))
            output_cost = ModelCatalogService._to_float(pricing.get("output"))
            return input_cost, output_cost

        return (
            ModelCatalogService._to_float(raw.get("input_cost")),
            ModelCatalogService._to_float(raw.get("output_cost")),
        )

    @staticmethod
    def _extract_capabilities(raw: dict[str, Any]) -> dict[str, bool]:
        modalities = raw.get("modalities") if isinstance(raw.get("modalities"), dict) else {}
        input_modalities = modalities.get("input") if isinstance(modalities.get("input"), list) else []

        lower_input = {str(item).lower() for item in input_modalities}

        return {
            "text": True,
            "vision": "image" in lower_input or bool(raw.get("vision")),
            "audio": "audio" in lower_input or bool(raw.get("audio")),
            "tool_call": bool(raw.get("tool_call") or raw.get("supports_tools")),
            "reasoning": bool(raw.get("reasoning") or raw.get("supports_reasoning")),
        }

    @staticmethod
    def _safe_str(value: Any, default: str = "") -> str:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned if cleaned else default
        return default

    @staticmethod
    def _to_float(value: Any) -> float | None:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return None
            try:
                return float(text)
            except ValueError:
                return None
        return None

    @staticmethod
    def _is_deprecated(model: ProviderModel) -> bool:
        return model.deprecated or model.status == "deprecated"

    def _is_fresh(self, snapshot: ModelCatalogSnapshot) -> bool:
        age_seconds = (datetime.now(tz=UTC) - snapshot.refreshed_at).total_seconds()
        return age_seconds < self._settings.model_cache_ttl_seconds
