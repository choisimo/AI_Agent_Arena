"""
Provider Service

Business logic for managing AI providers, including:
- Provider topology management
- Model discovery and caching
- Fallback chain management
- Conflict prevention
"""

from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime
import asyncio

from app.domain.models import AIProvider, AIModel, ProviderStatus, ProviderTopology, ModelStatus
from app.config.settings import get_config, ProviderConfig
from app.repository import get_provider_repository, get_model_cache_repository
from app.providers.connection import ConnectionManager, ConnectionError, AuthError


class ProviderError(Exception):
    """Provider service error"""
    pass


class ModelNotFoundError(ProviderError):
    """Model not found error"""
    def __init__(self, model_id: str):
        self.model_id = model_id
        super().__init__(f"Model '{model_id}' not found")


class ProviderNotFoundError(ProviderError):
    """Provider not found error"""
    def __init__(self, provider_id: str):
        self.provider_id = provider_id
        super().__init__(f"Provider '{provider_id}' not found")


class ProviderService:
    """Service for managing AI providers"""
    
    def __init__(self):
        self._provider_repo = get_provider_repository()
        self._model_cache = get_model_cache_repository()
        self._connection_manager = ConnectionManager()
        self._config = get_config()
        self._lock = asyncio.Lock()
    
    async def initialize(self) -> None:
        """Initialize providers from configuration"""
        # Load providers from config
        for provider_config in self._config.providers:
            provider = AIProvider(
                id=provider_config.id,
                name=provider_config.name,
                base_url=provider_config.base_url,
                api_base=provider_config.api_base,
                topology=ProviderTopology(
                    id=provider_config.id,
                    priority=provider_config.priority,
                    fallback_providers=provider_config.fallback_providers,
                ),
            )
            await self._provider_repo.save(provider)
        
        # Refresh models for all providers
        await self.refresh_all_models()
    
    async def shutdown(self) -> None:
        """Shutdown all provider connections"""
        await self._connection_manager.close_all()
    
    async def get_all_providers(self) -> Dict[str, AIProvider]:
        """Get all providers"""
        return await self._provider_repo.get_all()
    
    async def get_provider(self, provider_id: str) -> Optional[AIProvider]:
        """Get a specific provider"""
        return await self._provider_repo.get_by_id(provider_id)
    
    async def get_all_models(
        self,
        include_deprecated: bool = False
    ) -> Dict[str, AIModel]:
        """Get all models from all providers"""
        all_models = {}
        
        providers = await self._provider_repo.get_all()
        for provider in providers.values():
            for model in provider.models.values():
                if not include_deprecated and model.is_deprecated:
                    continue
                all_models[model.full_id] = model
        
        return all_models
    
    async def get_model(self, model_id: str) -> Optional[AIModel]:
        """Get a specific model by ID"""
        # Handle full_id format (provider_id/model_id)
        if "/" in model_id:
            provider_id, model_id_only = model_id.split("/", 1)
            provider = await self._provider_repo.get_by_id(provider_id)
            if provider:
                return provider.get_model(model_id_only)
        
        # Search all providers
        providers = await self._provider_repo.get_all()
        for provider in providers.values():
            model = provider.get_model(model_id)
            if model:
                return model
        
        return None
    
    async def resolve_model(self, model_id: str) -> Tuple[str, str]:
        """Resolve model ID to provider_id and model_id tuple"""
        # If already in provider/model format
        if "/" in model_id:
            provider_id, model_id_only = model_id.split("/", 1)
            provider = await self._provider_repo.get_by_id(provider_id)
            if provider and provider.get_model(model_id_only):
                return (provider_id, model_id_only)
        
        # Search all providers
        providers = await self._provider_repo.get_all()
        for provider in providers.values():
            model = provider.get_model(model_id)
            if model:
                return (provider.id, model.id)
        
        # Fallback to default
        default = await self.get_default_model()
        if default:
            return (default.provider_id, default.id)
        
        raise ModelNotFoundError(model_id)
    
    async def get_default_model(self) -> Optional[AIModel]:
        """Get default model based on provider priority and preferences"""
        providers = await self._provider_repo.get_all()
        
        # Sort by topology priority
        sorted_providers = sorted(
            providers.values(),
            key=lambda p: p.topology.priority if p.topology else 0,
            reverse=True
        )
        
        # Find first available model from highest priority provider
        for provider in sorted_providers:
            if not provider.is_connected:
                continue
            
            available_models = list(provider.available_models.values())
            if available_models:
                # Prefer certain models if available
                preferred = ["gpt-4", "gpt-4o", "claude-3", "claude-3-opus"]
                for pref in preferred:
                    for model in available_models:
                        if pref in model.id.lower():
                            return model
                
                return available_models[0]
        
        return None
    
    async def refresh_models(self, provider_id: str, force: bool = False) -> int:
        """Refresh models for a specific provider"""
        provider = await self._provider_repo.get_by_id(provider_id)
        if not provider:
            raise ProviderNotFoundError(provider_id)
        
        # Check cache first
        if not force:
            cache_valid = await self._model_cache.is_cache_valid(
                provider_id,
                self._config.providers[0].models_refresh_interval if self._config.providers else 3600
            )
            if cache_valid:
                cached = await self._model_cache.get_cached_models(provider_id)
                if cached:
                    await self._provider_repo.update_models(provider_id, cached)
                    return len(cached)
        
        # Fetch from provider
        try:
            config = self._get_provider_config(provider_id)
            if not config:
                raise ProviderError(f"No configuration for provider {provider_id}")
            
            connection = await self._connection_manager.get_connection(provider, config)
            
            models = await connection.fetch_models()
            
            # Filter deprecated models based on config
            if self._config.model_filter.exclude_deprecated:
                models = {
                    k: v for k, v in models.items()
                    if not v.is_deprecated
                }
            
            # Update provider
            await self._provider_repo.update_models(provider_id, models)
            
            # Update cache
            await self._model_cache.cache_models(provider_id, models)
            
            # Update provider status
            provider.status = ProviderStatus.CONNECTED
            provider.last_health_check = datetime.utcnow()
            await self._provider_repo.save(provider)
            
            return len(models)
        
        except AuthError as e:
            provider.status = ProviderStatus.AUTH_REQUIRED
            provider.error_count += 1
            provider.last_error = str(e)
            await self._provider_repo.save(provider)
            raise
        
        except ConnectionError as e:
            provider.status = ProviderStatus.ERROR
            provider.error_count += 1
            provider.last_error = str(e)
            await self._provider_repo.save(provider)
            raise
    
    async def refresh_all_models(self, force: bool = False) -> Dict[str, int]:
        """Refresh models for all providers"""
        results = {}
        providers = await self._provider_repo.get_all()
        
        for provider_id in providers.keys():
            try:
                count = await self.refresh_models(provider_id, force)
                results[provider_id] = count
            except Exception as e:
                results[provider_id] = -1  # Error
        
        return results
    
    async def check_provider_health(self, provider_id: str) -> bool:
        """Check if a provider is healthy"""
        provider = await self._provider_repo.get_by_id(provider_id)
        if not provider:
            return False
        
        try:
            config = self._get_provider_config(provider_id)
            if not config:
                return False
            
            connection = await self._connection_manager.get_connection(provider, config)
            is_healthy = await connection.check_health()
            
            if is_healthy:
                provider.status = ProviderStatus.CONNECTED
            else:
                provider.status = ProviderStatus.ERROR
            
            provider.last_health_check = datetime.utcnow()
            await self._provider_repo.save(provider)
            
            return is_healthy
        
        except Exception:
            provider.status = ProviderStatus.ERROR
            await self._provider_repo.save(provider)
            return False
    
    async def get_fallback_chain(self, provider_id: str) -> List[str]:
        """Get fallback chain for a provider"""
        provider = await self._provider_repo.get_by_id(provider_id)
        if not provider or not provider.topology:
            return []
        
        chain = []
        for fallback_id in provider.topology.fallback_providers:
            fallback = await self._provider_repo.get_by_id(fallback_id)
            if fallback and fallback.is_connected:
                chain.append(fallback_id)
        
        return chain
    
    async def can_handle_model(self, provider_id: str, model_id: str) -> bool:
        """Check if provider can handle a specific model (topology check)"""
        provider = await self._provider_repo.get_by_id(provider_id)
        if not provider:
            return False
        
        # Check if model exists in provider
        model = provider.get_model(model_id)
        if model:
            return True
        
        # Check topology for shared models
        if provider.topology:
            return provider.topology.can_handle_model(model_id)
        
        return False
    
    async def remove_deprecated_models(self) -> Dict[str, List[str]]:
        """Remove deprecated models from all providers, returns removed models by provider"""
        removed = {}
        providers = await self._provider_repo.get_all()
        
        for provider_id, provider in providers.items():
            deprecated = provider.remove_deprecated_models()
            if deprecated:
                removed[provider_id] = [m.id for m in deprecated]
                await self._provider_repo.save(provider)
        
        return removed
    
    def _get_provider_config(self, provider_id: str) -> Optional[ProviderConfig]:
        """Get configuration for a provider"""
        for config in self._config.providers:
            if config.id == provider_id:
                return config
        return None


class AutoUpdateService:
    """Service for auto-updating model information"""
    
    def __init__(self, provider_service: ProviderService):
        self.provider_service = provider_service
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._update_interval = 3600  # 1 hour default
    
    async def start(self, interval_seconds: int = 3600) -> None:
        """Start auto-update service"""
        self._update_interval = interval_seconds
        self._running = True
        self._task = asyncio.create_task(self._update_loop())
    
    async def stop(self) -> None:
        """Stop auto-update service"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
    
    async def _update_loop(self) -> None:
        """Main update loop"""
        while self._running:
            try:
                await self._perform_update()
                await asyncio.sleep(self._update_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"Auto-update error: {e}")
                await asyncio.sleep(60)  # Wait 1 minute on error
    
    async def _perform_update(self) -> None:
        """Perform model update"""
        try:
            # Remove deprecated models
            removed = await self.provider_service.remove_deprecated_models()
            if removed:
                print(f"Removed deprecated models: {removed}")
            
            # Refresh all models
            results = await self.provider_service.refresh_all_models()
            print(f"Model refresh completed: {results}")
        
        except Exception as e:
            print(f"Update failed: {e}")
    
    async def trigger_update(self) -> Dict[str, int]:
        """Manually trigger an update"""
        await self._perform_update()
        providers = await self.provider_service.get_all_providers()
        return {
            pid: len(p.models) for pid, p in providers.items()
        }


# Global service instance
_provider_service: Optional[ProviderService] = None
_auto_update_service: Optional[AutoUpdateService] = None


async def init_provider_service() -> ProviderService:
    """Initialize and return provider service"""
    global _provider_service, _auto_update_service
    
    if _provider_service is None:
        _provider_service = ProviderService()
        await _provider_service.initialize()
        
        # Start auto-update service
        _auto_update_service = AutoUpdateService(_provider_service)
        await _auto_update_service.start()
    
    return _provider_service


async def shutdown_provider_service() -> None:
    """Shutdown provider service"""
    global _provider_service, _auto_update_service
    
    if _auto_update_service:
        await _auto_update_service.stop()
    
    if _provider_service:
        await _provider_service.shutdown()
    
    _provider_service = None
    _auto_update_service = None


def get_provider_service() -> ProviderService:
    """Get provider service instance"""
    if _provider_service is None:
        raise ProviderError("Provider service not initialized")
    return _provider_service
