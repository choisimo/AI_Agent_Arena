"""
Repository Layer

Data access layer for managing providers, models, sessions, and other entities.
Supports multiple storage backends: in-memory, Redis, and persistent storage.
"""

from typing import Any, Dict, List, Optional, Set
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
import json
import asyncio

from app.domain.models import AIProvider, AIModel, ChatSession, ModelStatus
from app.config.settings import get_config, CacheConfig


class RepositoryError(Exception):
    """Repository operation error"""
    pass


class BaseRepository(ABC):
    """Base repository interface"""
    
    @abstractmethod
    async def connect(self) -> None:
        """Connect to storage backend"""
        pass
    
    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from storage backend"""
        pass


class ProviderRepository(BaseRepository):
    """Repository for provider management"""
    
    @abstractmethod
    async def get_all(self) -> Dict[str, AIProvider]:
        """Get all providers"""
        pass
    
    @abstractmethod
    async def get_by_id(self, provider_id: str) -> Optional[AIProvider]:
        """Get provider by ID"""
        pass
    
    @abstractmethod
    async def save(self, provider: AIProvider) -> None:
        """Save or update provider"""
        pass
    
    @abstractmethod
    async def delete(self, provider_id: str) -> bool:
        """Delete provider"""
        pass
    
    @abstractmethod
    async def update_models(self, provider_id: str, models: Dict[str, AIModel]) -> None:
        """Update provider models"""
        pass


class InMemoryProviderRepository(ProviderRepository):
    """In-memory provider repository"""
    
    def __init__(self):
        self._providers: Dict[str, AIProvider] = {}
        self._lock = asyncio.Lock()
    
    async def connect(self) -> None:
        pass
    
    async def disconnect(self) -> None:
        pass
    
    async def get_all(self) -> Dict[str, AIProvider]:
        async with self._lock:
            return dict(self._providers)
    
    async def get_by_id(self, provider_id: str) -> Optional[AIProvider]:
        async with self._lock:
            return self._providers.get(provider_id)
    
    async def save(self, provider: AIProvider) -> None:
        async with self._lock:
            self._providers[provider.id] = provider
    
    async def delete(self, provider_id: str) -> bool:
        async with self._lock:
            if provider_id in self._providers:
                del self._providers[provider_id]
                return True
            return False
    
    async def update_models(self, provider_id: str, models: Dict[str, AIModel]) -> None:
        async with self._lock:
            if provider_id in self._providers:
                self._providers[provider_id].models = models


class SessionRepository(BaseRepository):
    """Repository for chat session management"""
    
    @abstractmethod
    async def get_by_id(self, session_id: str) -> Optional[ChatSession]:
        """Get session by ID"""
        pass
    
    @abstractmethod
    async def save(self, session: ChatSession) -> None:
        """Save or update session"""
        pass
    
    @abstractmethod
    async def delete(self, session_id: str) -> bool:
        """Delete session"""
        pass
    
    @abstractmethod
    async def list_sessions(
        self,
        limit: int = 50,
        offset: int = 0
    ) -> List[ChatSession]:
        """List sessions with pagination"""
        pass


class InMemorySessionRepository(SessionRepository):
    """In-memory session repository"""
    
    def __init__(self, ttl: Optional[int] = None):
        self._sessions: Dict[str, ChatSession] = {}
        self._access_times: Dict[str, datetime] = {}
        self._ttl = ttl  # Time to live in seconds
        self._lock = asyncio.Lock()
    
    async def connect(self) -> None:
        pass
    
    async def disconnect(self) -> None:
        pass
    
    async def get_by_id(self, session_id: str) -> Optional[ChatSession]:
        async with self._lock:
            session = self._sessions.get(session_id)
            if session:
                self._access_times[session_id] = datetime.utcnow()
            return session
    
    async def save(self, session: ChatSession) -> None:
        async with self._lock:
            self._sessions[session.id] = session
            self._access_times[session.id] = datetime.utcnow()
    
    async def delete(self, session_id: str) -> bool:
        async with self._lock:
            if session_id in self._sessions:
                del self._sessions[session_id]
                del self._access_times[session_id]
                return True
            return False
    
    async def list_sessions(
        self,
        limit: int = 50,
        offset: int = 0
    ) -> List[ChatSession]:
        async with self._lock:
            # Sort by updated_at descending
            sorted_sessions = sorted(
                self._sessions.values(),
                key=lambda s: s.updated_at or datetime.min,
                reverse=True
            )
            return sorted_sessions[offset:offset + limit]
    
    async def cleanup_expired(self) -> int:
        """Remove expired sessions, returns count of removed sessions"""
        if not self._ttl:
            return 0
        
        async with self._lock:
            now = datetime.utcnow()
            expired = [
                sid for sid, last_access in self._access_times.items()
                if (now - last_access).total_seconds() > self._ttl
            ]
            for sid in expired:
                self._sessions.pop(sid, None)
                self._access_times.pop(sid, None)
            return len(expired)


class ModelCacheRepository(BaseRepository):
    """Repository for model caching and metadata"""
    
    @abstractmethod
    async def get_cached_models(
        self,
        provider_id: str,
        max_age: Optional[int] = None
    ) -> Optional[Dict[str, AIModel]]:
        """Get cached models for provider"""
        pass
    
    @abstractmethod
    async def cache_models(
        self,
        provider_id: str,
        models: Dict[str, AIModel],
        ttl: Optional[int] = None
    ) -> None:
        """Cache models for provider"""
        pass
    
    @abstractmethod
    async def get_model_info(
        self,
        provider_id: str,
        model_id: str
    ) -> Optional[AIModel]:
        """Get specific model info"""
        pass
    
    @abstractmethod
    async def is_cache_valid(
        self,
        provider_id: str,
        max_age: int
    ) -> bool:
        """Check if cache is still valid"""
        pass
    
    @abstractmethod
    async def invalidate(self, provider_id: Optional[str] = None) -> None:
        """Invalidate cache for provider or all providers"""
        pass


class InMemoryModelCacheRepository(ModelCacheRepository):
    """In-memory model cache repository"""
    
    def __init__(self):
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._cache_time: Dict[str, datetime] = {}
        self._lock = asyncio.Lock()
    
    async def connect(self) -> None:
        pass
    
    async def disconnect(self) -> None:
        pass
    
    async def get_cached_models(
        self,
        provider_id: str,
        max_age: Optional[int] = None
    ) -> Optional[Dict[str, AIModel]]:
        async with self._lock:
            cache_key = f"models:{provider_id}"
            
            if cache_key not in self._cache:
                return None
            
            if max_age:
                cache_time = self._cache_time.get(cache_key)
                if cache_time:
                    age = (datetime.utcnow() - cache_time).total_seconds()
                    if age > max_age:
                        return None
            
            models_data = self._cache[cache_key]
            return {
                k: AIModel.from_dict(v) if isinstance(v, dict) else v
                for k, v in models_data.items()
            }
    
    async def cache_models(
        self,
        provider_id: str,
        models: Dict[str, AIModel],
        ttl: Optional[int] = None
    ) -> None:
        async with self._lock:
            cache_key = f"models:{provider_id}"
            self._cache[cache_key] = {
                k: v.to_dict() if hasattr(v, 'to_dict') else v
                for k, v in models.items()
            }
            self._cache_time[cache_key] = datetime.utcnow()
    
    async def get_model_info(
        self,
        provider_id: str,
        model_id: str
    ) -> Optional[AIModel]:
        async with self._lock:
            models = await self.get_cached_models(provider_id)
            if models:
                return models.get(model_id)
            return None
    
    async def is_cache_valid(self, provider_id: str, max_age: int) -> bool:
        async with self._lock:
            cache_key = f"models:{provider_id}"
            if cache_key not in self._cache:
                return False
            
            cache_time = self._cache_time.get(cache_key)
            if not cache_time:
                return False
            
            age = (datetime.utcnow() - cache_time).total_seconds()
            return age <= max_age
    
    async def invalidate(self, provider_id: Optional[str] = None) -> None:
        async with self._lock:
            if provider_id:
                cache_key = f"models:{provider_id}"
                self._cache.pop(cache_key, None)
                self._cache_time.pop(cache_key, None)
            else:
                self._cache.clear()
                self._cache_time.clear()


class RepositoryFactory:
    """Factory for creating repository instances"""
    
    @staticmethod
    def create_provider_repository(cache_type: str = "memory") -> ProviderRepository:
        """Create provider repository based on cache type"""
        if cache_type == "memory":
            return InMemoryProviderRepository()
        # TODO: Implement Redis and other storage backends
        raise ValueError(f"Unsupported cache type: {cache_type}")
    
    @staticmethod
    def create_session_repository(
        cache_type: str = "memory",
        ttl: Optional[int] = None
    ) -> SessionRepository:
        """Create session repository based on cache type"""
        if cache_type == "memory":
            return InMemorySessionRepository(ttl=ttl)
        # TODO: Implement Redis and other storage backends
        raise ValueError(f"Unsupported cache type: {cache_type}")
    
    @staticmethod
    def create_model_cache_repository(cache_type: str = "memory") -> ModelCacheRepository:
        """Create model cache repository based on cache type"""
        if cache_type == "memory":
            return InMemoryModelCacheRepository()
        # TODO: Implement Redis and other storage backends
        raise ValueError(f"Unsupported cache type: {cache_type}")


# Global repository instances
_provider_repo: Optional[ProviderRepository] = None
_session_repo: Optional[SessionRepository] = None
_model_cache_repo: Optional[ModelCacheRepository] = None


async def init_repositories():
    """Initialize global repository instances"""
    global _provider_repo, _session_repo, _model_cache_repo
    
    config = get_config()
    cache_type = config.cache.type
    
    _provider_repo = RepositoryFactory.create_provider_repository(cache_type)
    _session_repo = RepositoryFactory.create_session_repository(
        cache_type,
        ttl=config.cache.ttl
    )
    _model_cache_repo = RepositoryFactory.create_model_cache_repository(cache_type)
    
    await _provider_repo.connect()
    await _session_repo.connect()
    await _model_cache_repo.connect()


async def close_repositories():
    """Close all repository connections"""
    global _provider_repo, _session_repo, _model_cache_repo
    
    if _provider_repo:
        await _provider_repo.disconnect()
    if _session_repo:
        await _session_repo.disconnect()
    if _model_cache_repo:
        await _model_cache_repo.disconnect()


def get_provider_repository() -> ProviderRepository:
    """Get provider repository instance"""
    if _provider_repo is None:
        raise RepositoryError("Repositories not initialized. Call init_repositories() first.")
    return _provider_repo


def get_session_repository() -> SessionRepository:
    """Get session repository instance"""
    if _session_repo is None:
        raise RepositoryError("Repositories not initialized. Call init_repositories() first.")
    return _session_repo


def get_model_cache_repository() -> ModelCacheRepository:
    """Get model cache repository instance"""
    if _model_cache_repo is None:
        raise RepositoryError("Repositories not initialized. Call init_repositories() first.")
    return _model_cache_repo
