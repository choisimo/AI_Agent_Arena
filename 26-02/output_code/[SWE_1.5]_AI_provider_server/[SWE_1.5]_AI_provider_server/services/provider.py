"""
Provider Service Layer

Business logic for provider and model management.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from domains.provider import (
    ModelInfo, 
    ProviderConfig, 
    ProviderTopology, 
    ModelRegistry,
    ModelCapability,
    ModelStatus,
    ProviderType,
    AuthType,
)
from dtos.provider import (
    ProviderCreateRequest,
    ProviderUpdateRequest,
    ModelCreateRequest,
    ModelUpdateRequest,
    ModelListRequest,
    ProviderSyncRequest,
    ProviderResponse,
    ModelResponse,
    ProviderListResponse,
    ModelListResponse,
    ProviderSyncResponse,
    ProviderHealthResponse,
    TopologyAnalysisResponse,
)
from repositories.provider import ProviderRepository
from adapters.provider_adapters import ProviderAdapterManager
from utils.cache import CacheManager
from utils.logger import get_logger
from utils.metrics import MetricsCollector
from utils.errors import ProviderError, ModelError, ValidationError

logger = get_logger(__name__)


class ProviderService:
    """Service for provider and model management."""

    def __init__(
        self,
        repository: ProviderRepository,
        adapter_manager: ProviderAdapterManager,
        cache_manager: CacheManager,
        metrics: MetricsCollector,
    ):
        self.repository = repository
        self.adapter_manager = adapter_manager
        self.cache = cache_manager
        self.metrics = metrics
        self._sync_lock = asyncio.Lock()

    async def create_provider(self, request: ProviderCreateRequest) -> ProviderResponse:
        """Create a new provider."""
        try:
            # Validate provider configuration
            await self._validate_provider_config(request)
            
            # Create provider
            provider = await self.repository.create_provider(request)
            
            # Initialize adapter
            await self.adapter_manager.register_provider(provider)
            
            # Record metrics
            self.metrics.increment_counter("providers_created", tags={"type": provider.type.value})
            
            logger.info(f"Created provider: {provider.name}")
            return self._to_provider_response(provider)
            
        except Exception as e:
            logger.error(f"Failed to create provider: {e}")
            raise ProviderError(f"Failed to create provider: {e}")

    async def get_provider(self, name: str) -> Optional[ProviderResponse]:
        """Get provider by name."""
        provider = await self.repository.get_provider(name)
        if provider:
            return self._to_provider_response(provider)
        return None

    async def get_all_providers(self, enabled_only: bool = False) -> ProviderListResponse:
        """Get all providers."""
        providers = await self.repository.get_all_providers(enabled_only)
        
        responses = [self._to_provider_response(p) for p in providers]
        enabled_count = sum(1 for p in providers if p.enabled)
        
        return ProviderListResponse(
            providers=responses,
            total=len(providers),
            enabled=enabled_count,
            disabled=len(providers) - enabled_count,
        )

    async def update_provider(self, name: str, request: ProviderUpdateRequest) -> Optional[ProviderResponse]:
        """Update provider."""
        try:
            # Validate update data
            await self._validate_provider_update(name, request)
            
            provider = await self.repository.update_provider(name, request)
            if not provider:
                return None
            
            # Update adapter
            await self.adapter_manager.update_provider(provider)
            
            logger.info(f"Updated provider: {provider.name}")
            return self._to_provider_response(provider)
            
        except Exception as e:
            logger.error(f"Failed to update provider {name}: {e}")
            raise ProviderError(f"Failed to update provider: {e}")

    async def delete_provider(self, name: str) -> bool:
        """Delete provider."""
        try:
            # Check if provider has active models
            models = await self.repository.get_models_by_provider(name)
            active_models = [m for m in models if m.is_active()]
            
            if active_models:
                raise ProviderError(f"Cannot delete provider '{name}' with {len(active_models)} active models")
            
            # Delete provider
            success = await self.repository.delete_provider(name)
            if success:
                # Unregister adapter
                await self.adapter_manager.unregister_provider(name)
                
                logger.info(f"Deleted provider: {name}")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Failed to delete provider {name}: {e}")
            raise ProviderError(f"Failed to delete provider: {e}")

    async def sync_provider_models(self, request: ProviderSyncRequest) -> ProviderSyncResponse:
        """Sync models from provider."""
        async with self._sync_lock:
            try:
                provider = await self.repository.get_provider(request.provider_name)
                if not provider:
                    raise ProviderError(f"Provider '{request.provider_name}' not found")
                
                if not provider.enabled:
                    raise ProviderError(f"Provider '{request.provider_name}' is disabled")
                
                # Get adapter
                adapter = self.adapter_manager.get_adapter(provider.name)
                if not adapter:
                    raise ProviderError(f"No adapter found for provider '{provider.name}'")
                
                # Fetch models from provider
                start_time = datetime.utcnow()
                remote_models = await adapter.fetch_models(force_refresh=request.force_refresh)
                sync_time = datetime.utcnow()
                
                # Get existing models
                existing_models = await self.repository.get_models_by_provider(provider.name)
                existing_map = {m.id: m for m in existing_models}
                
                # Sync models
                models_added = 0
                models_updated = 0
                models_removed = 0
                errors = []
                
                # Add/update models
                for remote_model in remote_models:
                    try:
                        if remote_model.id in existing_map:
                            # Update existing model
                            existing = existing_map[remote_model.id]
                            if self._model_changed(existing, remote_model):
                                update_data = self._model_to_update_request(remote_model)
                                await self.repository.update_model(remote_model.id, update_data)
                                models_updated += 1
                        else:
                            # Add new model
                            create_data = self._model_to_create_request(remote_model)
                            await self.repository.create_model(create_data)
                            models_added += 1
                    except Exception as e:
                        errors.append(f"Failed to sync model {remote_model.id}: {e}")
                        logger.error(f"Model sync error: {e}")
                
                # Remove deprecated models
                remote_ids = {m.id for m in remote_models}
                for existing_id, existing_model in existing_map.items():
                    if existing_id not in remote_ids:
                        # Mark as deprecated instead of deleting
                        update_data = ModelUpdateRequest(
                            deprecated=True,
                            deprecation_date=datetime.utcnow(),
                            status=ModelStatus.DEPRECATED,
                        )
                        await self.repository.update_model(existing_id, update_data)
                        models_removed += 1
                
                # Update provider last sync
                await self._update_provider_sync_time(provider.name, sync_time)
                
                # Record metrics
                self.metrics.increment_counter(
                    "provider_syncs",
                    tags={
                        "provider": provider.name,
                        "status": "success" if not errors else "partial",
                    }
                )
                
                logger.info(f"Synced provider {provider.name}: +{models_added} ~{models_updated} -{models_removed}")
                
                return ProviderSyncResponse(
                    provider_name=provider.name,
                    sync_status="success" if not errors else "partial",
                    models_found=len(remote_models),
                    models_added=models_added,
                    models_updated=models_updated,
                    models_removed=models_removed,
                    errors=errors,
                    sync_time=sync_time,
                )
                
            except Exception as e:
                logger.error(f"Failed to sync provider {request.provider_name}: {e}")
                self.metrics.increment_counter(
                    "provider_syncs",
                    tags={"provider": request.provider_name, "status": "error"},
                )
                raise ProviderError(f"Failed to sync provider: {e}")

    async def create_model(self, request: ModelCreateRequest) -> ModelResponse:
        """Create a new model."""
        try:
            # Validate model configuration
            await self._validate_model_config(request)
            
            # Create model
            model = await self.repository.create_model(request)
            
            # Record metrics
            self.metrics.increment_counter(
                "models_created",
                tags={"provider": model.provider_name},
            )
            
            logger.info(f"Created model: {model.id}")
            return self._to_model_response(model)
            
        except Exception as e:
            logger.error(f"Failed to create model: {e}")
            raise ModelError(f"Failed to create model: {e}")

    async def get_model(self, model_id: str) -> Optional[ModelResponse]:
        """Get model by ID."""
        model = await self.repository.get_model(model_id)
        if model:
            return self._to_model_response(model)
        return None

    async def list_models(self, request: ModelListRequest) -> ModelListResponse:
        """List models with filters."""
        try:
            models, total = await self.repository.list_models(request)
            
            responses = [self._to_model_response(m) for m in models]
            has_more = (request.offset + request.limit) < total
            
            return ModelListResponse(
                models=responses,
                total=total,
                limit=request.limit,
                offset=request.offset,
                has_more=has_more,
            )
            
        except Exception as e:
            logger.error(f"Failed to list models: {e}")
            raise ModelError(f"Failed to list models: {e}")

    async def update_model(self, model_id: str, request: ModelUpdateRequest) -> Optional[ModelResponse]:
        """Update model."""
        try:
            model = await self.repository.update_model(model_id, request)
            if model:
                logger.info(f"Updated model: {model.id}")
                return self._to_model_response(model)
            return None
            
        except Exception as e:
            logger.error(f"Failed to update model {model_id}: {e}")
            raise ModelError(f"Failed to update model: {e}")

    async def delete_model(self, model_id: str) -> bool:
        """Delete model."""
        try:
            success = await self.repository.delete_model(model_id)
            if success:
                logger.info(f"Deleted model: {model_id}")
            return success
            
        except Exception as e:
            logger.error(f"Failed to delete model {model_id}: {e}")
            raise ModelError(f"Failed to delete model: {e}")

    async def check_provider_health(self, provider_name: str) -> ProviderHealthResponse:
        """Check provider health."""
        try:
            provider = await self.repository.get_provider(provider_name)
            if not provider:
                return ProviderHealthResponse(
                    provider_name=provider_name,
                    status="not_found",
                    last_check=datetime.utcnow(),
                )
            
            adapter = self.adapter_manager.get_adapter(provider_name)
            if not adapter:
                return ProviderHealthResponse(
                    provider_name=provider_name,
                    status="no_adapter",
                    last_check=datetime.utcnow(),
                )
            
            # Perform health check
            start_time = datetime.utcnow()
            is_healthy = await adapter.health_check()
            latency = int((datetime.utcnow() - start_time).total_seconds() * 1000)
            
            status = "healthy" if is_healthy else "unhealthy"
            
            # Record metrics
            self.metrics.gauge(
                "provider_health",
                1 if is_healthy else 0,
                tags={"provider": provider_name, "status": status},
            )
            self.metrics.histogram(
                "provider_latency",
                latency,
                tags={"provider": provider_name},
            )
            
            return ProviderHealthResponse(
                provider_name=provider_name,
                status=status,
                latency_ms=latency,
                last_check=datetime.utcnow(),
            )
            
        except Exception as e:
            logger.error(f"Health check failed for provider {provider_name}: {e}")
            return ProviderHealthResponse(
                provider_name=provider_name,
                status="error",
                error_message=str(e),
                last_check=datetime.utcnow(),
            )

    async def analyze_topology(self) -> TopologyAnalysisResponse:
        """Analyze provider topology for conflicts."""
        try:
            topology = await self.repository.get_topology()
            
            conflicts = topology.conflicts
            has_conflicts = topology.has_conflicts()
            
            # Generate recommendations
            recommendations = []
            if has_conflicts:
                recommendations.append("Resolve provider conflicts by adjusting priorities or disabling conflicting providers")
            
            enabled_providers = topology.get_enabled_providers()
            if len(enabled_providers) == 0:
                recommendations.append("Enable at least one provider for functionality")
            elif len(enabled_providers) == 1:
                recommendations.append("Consider adding backup providers for redundancy")
            
            # Check for deprecated models
            all_models = []
            for provider in enabled_providers:
                models = await self.repository.get_models_by_provider(provider.name)
                all_models.extend(models)
            
            deprecated_models = [m for m in all_models if m.deprecated]
            if deprecated_models:
                recommendations.append(f"Found {len(deprecated_models)} deprecated models - consider updating or removing")
            
            return TopologyAnalysisResponse(
                has_conflicts=has_conflicts,
                conflicts=conflicts,
                recommendations=recommendations,
                fallback_chain=topology.fallback_chain,
            )
            
        except Exception as e:
            logger.error(f"Failed to analyze topology: {e}")
            raise ProviderError(f"Failed to analyze topology: {e}")

    async def get_active_models(self) -> List[ModelResponse]:
        """Get all active models."""
        request = ModelListRequest(
            status=ModelStatus.ACTIVE,
            include_deprecated=False,
            limit=1000,
        )
        result = await self.list_models(request)
        return result.models

    async def get_models_by_capability(self, capability: ModelCapability) -> List[ModelResponse]:
        """Get models with specific capability."""
        request = ModelListRequest(
            capability=capability,
            status=ModelStatus.ACTIVE,
            include_deprecated=False,
            limit=1000,
        )
        result = await self.list_models(request)
        return result.models

    async def cleanup_deprecated_models(self, days_old: int = 30) -> Tuple[int, List[str]]:
        """Clean up deprecated models older than specified days."""
        cutoff_date = datetime.utcnow() - timedelta(days=days_old)
        
        # Get deprecated models
        request = ModelListRequest(
            status=ModelStatus.DEPRECATED,
            include_deprecated=True,
            limit=1000,
        )
        models, _ = await self.repository.list_models(request)
        
        removed_count = 0
        errors = []
        
        for model in models:
            if model.deprecation_date and model.deprecation_date < cutoff_date:
                try:
                    await self.repository.delete_model(model.id)
                    removed_count += 1
                    logger.info(f"Removed deprecated model: {model.id}")
                except Exception as e:
                    errors.append(f"Failed to remove model {model.id}: {e}")
                    logger.error(f"Failed to remove deprecated model {model.id}: {e}")
        
        return removed_count, errors

    async def _validate_provider_config(self, request: ProviderCreateRequest) -> None:
        """Validate provider configuration."""
        # Check if provider name already exists
        existing = await self.repository.get_provider(request.name)
        if existing:
            raise ValidationError(f"Provider '{request.name}' already exists")
        
        # Validate URL format
        if request.base_url and not self._is_valid_url(request.base_url):
            raise ValidationError("Invalid base_url format")
        
        if request.models_url and not self._is_valid_url(request.models_url):
            raise ValidationError("Invalid models_url format")
        
        # Validate authentication
        if request.auth_type == AuthType.API_KEY and not request.api_key:
            raise ValidationError("API key required for API_KEY authentication")

    async def _validate_provider_update(self, name: str, request: ProviderUpdateRequest) -> None:
        """Validate provider update."""
        # Check if provider exists
        existing = await self.repository.get_provider(name)
        if not existing:
            raise ValidationError(f"Provider '{name}' not found")
        
        # Validate URL format
        if request.base_url and not self._is_valid_url(request.base_url):
            raise ValidationError("Invalid base_url format")
        
        if request.models_url and not self._is_valid_url(request.models_url):
            raise ValidationError("Invalid models_url format")

    async def _validate_model_config(self, request: ModelCreateRequest) -> None:
        """Validate model configuration."""
        # Check if model ID already exists
        existing = await self.repository.get_model(request.id)
        if existing:
            raise ValidationError(f"Model '{request.id}' already exists")
        
        # Check if provider exists
        provider = await self.repository.get_provider(request.provider)
        if not provider:
            raise ValidationError(f"Provider '{request.provider}' not found")
        
        # Validate context length
        if request.context_length <= 0:
            raise ValidationError("Context length must be positive")
        
        # Validate max tokens
        if request.max_tokens and request.max_tokens > request.context_length:
            raise ValidationError("Max tokens cannot exceed context length")

    async def _update_provider_sync_time(self, provider_name: str, sync_time: datetime) -> None:
        """Update provider last sync time."""
        # This would update the provider record with sync time
        # Implementation depends on repository design
        pass

    def _model_changed(self, existing: ModelInfo, remote: ModelInfo) -> bool:
        """Check if model has changed."""
        return (
            existing.name != remote.name or
            existing.context_length != remote.context_length or
            existing.input_cost != remote.input_cost or
            existing.output_cost != remote.output_cost or
            existing.capabilities != remote.capabilities
        )

    def _model_to_create_request(self, model: ModelInfo) -> ModelCreateRequest:
        """Convert ModelInfo to ModelCreateRequest."""
        return ModelCreateRequest(
            id=model.id,
            name=model.name,
            provider=model.provider_name,
            context_length=model.context_length,
            max_tokens=model.max_tokens,
            input_cost=model.input_cost,
            output_cost=model.output_cost,
            capabilities=list(model.capabilities),
            status=ModelStatus(model.status.value),
            deprecated=model.deprecated,
            deprecation_date=model.deprecation_date,
            replacement_model=model.replacement_model,
            raw_data=model.raw_data,
        )

    def _model_to_update_request(self, model: ModelInfo) -> ModelUpdateRequest:
        """Convert ModelInfo to ModelUpdateRequest."""
        return ModelUpdateRequest(
            name=model.name,
            context_length=model.context_length,
            max_tokens=model.max_tokens,
            input_cost=model.input_cost,
            output_cost=model.output_cost,
            capabilities=list(model.capabilities),
            status=ModelStatus(model.status.value),
            deprecated=model.deprecated,
            deprecation_date=model.deprecation_date,
            replacement_model=model.replacement_model,
            raw_data=model.raw_data,
        )

    def _to_provider_response(self, provider: ProviderConfig) -> ProviderResponse:
        """Convert domain model to response DTO."""
        return ProviderResponse(
            name=provider.name,
            type=provider.type,
            base_url=provider.base_url,
            models_url=provider.models_url,
            timeout=provider.timeout,
            max_retries=provider.max_retries,
            auth_type=provider.auth_type,
            enabled=provider.enabled,
            priority=provider.priority,
            rate_limit=provider.rate_limit,
            capabilities=list(provider.capabilities),
            metadata=provider.metadata,
            created_at=datetime.utcnow(),  # Would come from actual record
            updated_at=datetime.utcnow(),
        )

    def _to_model_response(self, model: ModelInfo) -> ModelResponse:
        """Convert domain model to response DTO."""
        return ModelResponse(
            id=model.id,
            name=model.name,
            provider=model.provider_name,
            context_length=model.context_length,
            max_tokens=model.max_tokens,
            input_cost=model.input_cost,
            output_cost=model.output_cost,
            capabilities=list(model.capabilities),
            status=ModelStatus(model.status.value),
            deprecated=model.deprecated,
            deprecation_date=model.deprecation_date,
            replacement_model=model.replacement_model,
            created_at=datetime.utcnow(),  # Would come from actual record
            updated_at=datetime.utcnow(),
            last_updated=model.last_updated,
        )

    def _is_valid_url(self, url: str) -> bool:
        """Validate URL format."""
        try:
            from urllib.parse import urlparse
            result = urlparse(url)
            return all([result.scheme, result.netloc])
        except Exception:
            return False
