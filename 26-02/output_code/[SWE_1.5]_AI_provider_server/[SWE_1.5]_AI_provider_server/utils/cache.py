"""
Cache Management Utilities

Provides caching functionality with Redis backend and fallback to memory.
"""

import json
import pickle
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union

import redis.asyncio as redis
from config.settings import get_settings
from utils.logger import get_logger
from utils.errors import CacheError

logger = get_logger(__name__)


class BaseCacheBackend(ABC):
    """Base class for cache backends."""

    @abstractmethod
    async def get(self, key: str) -> Optional[Any]:
        """Get value by key."""
        pass

    @abstractmethod
    async def set(self, key: str, value: Any, expire: Optional[int] = None) -> bool:
        """Set value with optional expiration."""
        pass

    @abstractmethod
    async def delete(self, key: str) -> bool:
        """Delete key."""
        pass

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Check if key exists."""
        pass

    @abstractmethod
    async def clear(self) -> bool:
        """Clear all cache."""
        pass

    @abstractmethod
    async def keys(self, pattern: str = "*") -> List[str]:
        """Get keys matching pattern."""
        pass


class RedisCacheBackend(BaseCacheBackend):
    """Redis cache backend."""

    def __init__(self, redis_config):
        self.redis_config = redis_config
        self._client: Optional[redis.Redis] = None

    async def _get_client(self) -> redis.Redis:
        """Get Redis client."""
        if self._client is None:
            try:
                self._client = redis.from_url(
                    self.redis_config.url,
                    max_connections=self.redis_config.max_connections,
                    retry_on_timeout=self.redis_config.retry_on_timeout,
                    socket_timeout=self.redis_config.socket_timeout,
                    decode_responses=False,  # Handle binary data
                )
                
                # Test connection
                await self._client.ping()
                logger.info("Connected to Redis cache")
                
            except Exception as e:
                logger.error(f"Failed to connect to Redis: {e}")
                raise CacheError(f"Failed to connect to Redis: {e}")
        
        return self._client

    async def get(self, key: str) -> Optional[Any]:
        """Get value by key."""
        try:
            client = await self._get_client()
            value = await client.get(key)
            
            if value is None:
                return None
            
            # Try to deserialize
            try:
                return pickle.loads(value)
            except (pickle.PickleError, TypeError):
                # Fallback to JSON
                try:
                    return json.loads(value.decode('utf-8'))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    return value.decode('utf-8')
                    
        except Exception as e:
            logger.error(f"Cache get error for key '{key}': {e}")
            return None

    async def set(self, key: str, value: Any, expire: Optional[int] = None) -> bool:
        """Set value with optional expiration."""
        try:
            client = await self._get_client()
            
            # Serialize value
            try:
                serialized = pickle.dumps(value)
            except (pickle.PickleError, TypeError):
                # Fallback to JSON
                serialized = json.dumps(value).encode('utf-8')
            
            # Set with expiration
            if expire:
                return await client.setex(key, expire, serialized)
            else:
                return await client.set(key, serialized)
                
        except Exception as e:
            logger.error(f"Cache set error for key '{key}': {e}")
            return False

    async def delete(self, key: str) -> bool:
        """Delete key."""
        try:
            client = await self._get_client()
            result = await client.delete(key)
            return result > 0
            
        except Exception as e:
            logger.error(f"Cache delete error for key '{key}': {e}")
            return False

    async def exists(self, key: str) -> bool:
        """Check if key exists."""
        try:
            client = await self._get_client()
            result = await client.exists(key)
            return result > 0
            
        except Exception as e:
            logger.error(f"Cache exists error for key '{key}': {e}")
            return False

    async def clear(self) -> bool:
        """Clear all cache."""
        try:
            client = await self._get_client()
            await client.flushdb()
            logger.info("Cleared Redis cache")
            return True
            
        except Exception as e:
            logger.error(f"Cache clear error: {e}")
            return False

    async def keys(self, pattern: str = "*") -> List[str]:
        """Get keys matching pattern."""
        try:
            client = await self._get_client()
            keys = await client.keys(pattern)
            return [key.decode('utf-8') if isinstance(key, bytes) else key for key in keys]
            
        except Exception as e:
            logger.error(f"Cache keys error for pattern '{pattern}': {e}")
            return []

    async def close(self):
        """Close Redis connection."""
        if self._client:
            await self._client.close()
            self._client = None


class MemoryCacheBackend(BaseCacheBackend):
    """In-memory cache backend for development/testing."""

    def __init__(self):
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._lock = None

    async def _get_lock(self):
        """Get async lock."""
        if self._lock is None:
            import asyncio
            self._lock = asyncio.Lock()
        return self._lock

    async def get(self, key: str) -> Optional[Any]:
        """Get value by key."""
        async with await self._get_lock():
            if key not in self._cache:
                return None
            
            entry = self._cache[key]
            
            # Check expiration
            if entry.get("expire") and datetime.utcnow() > entry["expire"]:
                del self._cache[key]
                return None
            
            return entry["value"]

    async def set(self, key: str, value: Any, expire: Optional[int] = None) -> bool:
        """Set value with optional expiration."""
        async with await self._get_lock():
            entry = {"value": value}
            
            if expire:
                entry["expire"] = datetime.utcnow() + timedelta(seconds=expire)
            
            self._cache[key] = entry
            return True

    async def delete(self, key: str) -> bool:
        """Delete key."""
        async with await self._get_lock():
            if key in self._cache:
                del self._cache[key]
                return True
            return False

    async def exists(self, key: str) -> bool:
        """Check if key exists."""
        async with await self._get_lock():
            if key not in self._cache:
                return False
            
            entry = self._cache[key]
            
            # Check expiration
            if entry.get("expire") and datetime.utcnow() > entry["expire"]:
                del self._cache[key]
                return False
            
            return True

    async def clear(self) -> bool:
        """Clear all cache."""
        async with await self._get_lock():
            self._cache.clear()
            return True

    async def keys(self, pattern: str = "*") -> List[str]:
        """Get keys matching pattern."""
        async with await self._get_lock():
            import fnmatch
            
            # Simple pattern matching
            if pattern == "*":
                return list(self._cache.keys())
            
            return [key for key in self._cache.keys() if fnmatch.fnmatch(key, pattern)]


class CacheManager:
    """Cache manager with multiple backend support."""

    def __init__(self):
        self.settings = get_settings()
        self.backend: Optional[BaseCacheBackend] = None

    async def initialize(self) -> None:
        """Initialize cache backend."""
        try:
            if self.settings.cache.cache_backend == "redis":
                self.backend = RedisCacheBackend(self.settings.redis)
            else:
                # Default to memory cache
                self.backend = MemoryCacheBackend()
                logger.info("Using memory cache backend")
            
            logger.info(f"Initialized cache backend: {type(self.backend).__name__}")
            
        except Exception as e:
            logger.error(f"Failed to initialize cache: {e}")
            # Fallback to memory cache
            self.backend = MemoryCacheBackend()
            logger.warning("Falling back to memory cache")

    async def shutdown(self) -> None:
        """Shutdown cache manager."""
        if self.backend and hasattr(self.backend, 'close'):
            await self.backend.close()
        logger.info("Cache manager shutdown")

    async def get(self, key: str) -> Optional[Any]:
        """Get value by key."""
        if not self.backend:
            return None
        return await self.backend.get(key)

    async def set(self, key: str, value: Any, expire: Optional[int] = None) -> bool:
        """Set value with optional expiration."""
        if not self.backend:
            return False
        return await self.backend.set(key, value, expire)

    async def delete(self, key: str) -> bool:
        """Delete key."""
        if not self.backend:
            return False
        return await self.backend.delete(key)

    async def exists(self, key: str) -> bool:
        """Check if key exists."""
        if not self.backend:
            return False
        return await self.backend.exists(key)

    async def clear(self) -> bool:
        """Clear all cache."""
        if not self.backend:
            return False
        return await self.backend.clear()

    async def keys(self, pattern: str = "*") -> List[str]:
        """Get keys matching pattern."""
        if not self.backend:
            return []
        return await self.backend.keys(pattern)

    # Convenience methods for common patterns

    async def get_or_set(
        self,
        key: str,
        factory,
        expire: Optional[int] = None,
        *args,
        **kwargs
    ) -> Any:
        """Get value or set using factory function."""
        value = await self.get(key)
        if value is not None:
            return value
        
        # Generate value
        if callable(factory):
            value = await factory(*args, **kwargs) if asyncio.iscoroutinefunction(factory) else factory(*args, **kwargs)
        else:
            value = factory
        
        # Set in cache
        await self.set(key, value, expire)
        return value

    async def get_many(self, keys: List[str]) -> Dict[str, Any]:
        """Get multiple values."""
        result = {}
        for key in keys:
            value = await self.get(key)
            if value is not None:
                result[key] = value
        return result

    async def set_many(self, mapping: Dict[str, Any], expire: Optional[int] = None) -> bool:
        """Set multiple values."""
        success = True
        for key, value in mapping.items():
            if not await self.set(key, value, expire):
                success = False
        return success

    async def delete_many(self, keys: List[str]) -> int:
        """Delete multiple keys."""
        deleted = 0
        for key in keys:
            if await self.delete(key):
                deleted += 1
        return deleted

    async def increment(self, key: str, amount: int = 1) -> Optional[int]:
        """Increment numeric value."""
        current = await self.get(key)
        if current is None:
            new_value = amount
        else:
            try:
                new_value = int(current) + amount
            except (ValueError, TypeError):
                return None
        
        await self.set(key, new_value)
        return new_value

    async def expire(self, key: str, seconds: int) -> bool:
        """Set expiration for existing key."""
        if not await self.exists(key):
            return False
        
        value = await self.get(key)
        if value is not None:
            return await self.set(key, value, seconds)
        
        return False

    async def ttl(self, key: str) -> Optional[int]:
        """Get time to live for key."""
        # This would need backend-specific implementation
        # For now, return None (not supported)
        return None


# Global cache manager instance
_cache_manager: Optional[CacheManager] = None


async def get_cache_manager() -> CacheManager:
    """Get global cache manager instance."""
    global _cache_manager
    if _cache_manager is None:
        _cache_manager = CacheManager()
        await _cache_manager.initialize()
    return _cache_manager
