"""
Repository interfaces and implementations for data persistence.
"""

import json
import pickle
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, Union
from datetime import datetime

import redis.asyncio as redis
from chromadb import Client as ChromaClient
from chromadb.config import Settings as ChromaSettings

from domain.models import Session, Message, Model
from config.settings import get_settings


class RepositoryError(Exception):
    """Base exception for repository errors."""
    pass


class NotFoundError(RepositoryError):
    """Entity not found."""
    pass


class SessionRepository(ABC):
    """Abstract repository for session management."""

    @abstractmethod
    async def create(self, session: Session) -> Session:
        """Create a new session."""
        pass

    @abstractmethod
    async def get(self, session_id: str) -> Session:
        """Get session by ID."""
        pass

    @abstractmethod
    async def update(self, session: Session) -> Session:
        """Update an existing session."""
        pass

    @abstractmethod
    async def delete(self, session_id: str) -> None:
        """Delete a session."""
        pass

    @abstractmethod
    async def list(self, limit: int = 100, offset: int = 0) -> List[Session]:
        """List sessions."""
        pass

    @abstractmethod
    async def exists(self, session_id: str) -> bool:
        """Check if session exists."""
        pass


class RedisSessionRepository(SessionRepository):
    """Redis-based session repository."""

    def __init__(self):
        settings = get_settings()
        redis_config = settings.redis

        if not redis_config.enabled:
            raise RepositoryError("Redis is disabled")

        self.redis = redis.Redis(
            host=redis_config.host,
            port=redis_config.port,
            password=redis_config.password,
            db=redis_config.db,
            decode_responses=False,  # We handle serialization
        )
        self.key_prefix = redis_config.key_prefix
        self.ttl = redis_config.ttl_seconds

    def _make_key(self, session_id: str) -> str:
        """Make Redis key for session."""
        return f"{self.key_prefix}sessions:{session_id}"

    async def create(self, session: Session) -> Session:
        """Create a new session."""
        key = self._make_key(session.id)
        data = pickle.dumps(session.model_dump())
        await self.redis.set(key, data, ex=self.ttl)
        return session

    async def get(self, session_id: str) -> Session:
        """Get session by ID."""
        key = self._make_key(session_id)
        data = await self.redis.get(key)
        if not data:
            raise NotFoundError(f"Session {session_id} not found")

        session_data = pickle.loads(data)
        return Session(**session_data)

    async def update(self, session: Session) -> Session:
        """Update an existing session."""
        key = self._make_key(session.id)
        data = pickle.dumps(session.model_dump())
        await self.redis.set(key, data, ex=self.ttl)
        return session

    async def delete(self, session_id: str) -> None:
        """Delete a session."""
        key = self._make_key(session_id)
        await self.redis.delete(key)

    async def list(self, limit: int = 100, offset: int = 0) -> List[Session]:
        """List sessions."""
        pattern = f"{self.key_prefix}sessions:*"
        keys = await self.redis.keys(pattern)

        if offset >= len(keys):
            return []

        keys = keys[offset:offset + limit]

        sessions = []
        for key in keys:
            data = await self.redis.get(key)
            if data:
                try:
                    session_data = pickle.loads(data)
                    sessions.append(Session(**session_data))
                except Exception:
                    continue

        # Sort by updated_at descending
        sessions.sort(key=lambda s: s.updated_at, reverse=True)
        return sessions

    async def exists(self, session_id: str) -> bool:
        """Check if session exists."""
        key = self._make_key(session_id)
        return bool(await self.redis.exists(key))


class VectorRepository(ABC):
    """Abstract repository for vector embeddings."""

    @abstractmethod
    async def store_embedding(
        self,
        collection: str,
        id: str,
        embedding: List[float],
        metadata: Dict[str, Any],
    ) -> None:
        """Store an embedding."""
        pass

    @abstractmethod
    async def search_similar(
        self,
        collection: str,
        query_embedding: List[float],
        limit: int = 10,
        metadata_filter: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Search for similar embeddings."""
        pass

    @abstractmethod
    async def delete_embedding(self, collection: str, id: str) -> None:
        """Delete an embedding."""
        pass

    @abstractmethod
    async def list_collections(self) -> List[str]:
        """List all collections."""
        pass

    @abstractmethod
    async def create_collection(self, name: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """Create a new collection."""
        pass


class ChromaVectorRepository(VectorRepository):
    """ChromaDB-based vector repository."""

    def __init__(self):
        settings = get_settings()
        vector_config = settings.vector_db

        if not vector_config.enabled:
            raise RepositoryError("Vector DB is disabled")

        chroma_settings = ChromaSettings(
            chroma_server_host=vector_config.host,
            chroma_server_http_port=vector_config.port,
            chroma_api_impl="chromadb.api.fastapi.FastAPI",
        )

        self.client = ChromaClient(chroma_settings)
        self.default_collection = vector_config.collection

    async def store_embedding(
        self,
        collection: str,
        id: str,
        embedding: List[float],
        metadata: Dict[str, Any],
    ) -> None:
        """Store an embedding."""
        try:
            coll = self.client.get_or_create_collection(collection)
            coll.add(
                ids=[id],
                embeddings=[embedding],
                metadatas=[metadata],
            )
        except Exception as e:
            raise RepositoryError(f"Failed to store embedding: {e}")

    async def search_similar(
        self,
        collection: str,
        query_embedding: List[float],
        limit: int = 10,
        metadata_filter: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Search for similar embeddings."""
        try:
            coll = self.client.get_collection(collection)
            results = coll.query(
                query_embeddings=[query_embedding],
                n_results=limit,
                where=metadata_filter,
            )

            items = []
            for i in range(len(results["ids"][0])):
                item = {
                    "id": results["ids"][0][i],
                    "embedding": results["embeddings"][0][i] if results["embeddings"] else None,
                    "metadata": results["metadatas"][0][i],
                    "distance": results["distances"][0][i] if results["distances"] else None,
                }
                items.append(item)

            return items
        except Exception as e:
            raise RepositoryError(f"Failed to search embeddings: {e}")

    async def delete_embedding(self, collection: str, id: str) -> None:
        """Delete an embedding."""
        try:
            coll = self.client.get_collection(collection)
            coll.delete(ids=[id])
        except Exception as e:
            raise RepositoryError(f"Failed to delete embedding: {e}")

    async def list_collections(self) -> List[str]:
        """List all collections."""
        try:
            collections = self.client.list_collections()
            return [coll.name for coll in collections]
        except Exception as e:
            raise RepositoryError(f"Failed to list collections: {e}")

    async def create_collection(self, name: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """Create a new collection."""
        try:
            self.client.create_collection(name, metadata=metadata or {})
        except Exception as e:
            raise RepositoryError(f"Failed to create collection: {e}")


class ModelRepository(ABC):
    """Abstract repository for model information."""

    @abstractmethod
    async def store_model(self, model: Model) -> None:
        """Store model information."""
        pass

    @abstractmethod
    async def get_model(self, model_id: str) -> Model:
        """Get model by ID."""
        pass

    @abstractmethod
    async def list_models(self, provider: Optional[str] = None) -> List[Model]:
        """List models, optionally filtered by provider."""
        pass

    @abstractmethod
    async def update_model(self, model: Model) -> None:
        """Update model information."""
        pass

    @abstractmethod
    async def delete_model(self, model_id: str) -> None:
        """Delete model."""
        pass


class RedisModelRepository(ModelRepository):
    """Redis-based model repository."""

    def __init__(self):
        settings = get_settings()
        redis_config = settings.redis

        if not redis_config.enabled:
            raise RepositoryError("Redis is disabled")

        self.redis = redis.Redis(
            host=redis_config.host,
            port=redis_config.port,
            password=redis_config.password,
            db=redis_config.db,
            decode_responses=False,
        )
        self.key_prefix = redis_config.key_prefix
        self.ttl = redis_config.ttl_seconds * 24  # Longer TTL for models

    def _make_key(self, model_id: str) -> str:
        """Make Redis key for model."""
        return f"{self.key_prefix}models:{model_id}"

    def _make_provider_key(self, provider: str) -> str:
        """Make Redis key for provider models list."""
        return f"{self.key_prefix}providers:{provider}:models"

    async def store_model(self, model: Model) -> None:
        """Store model information."""
        key = self._make_key(model.id)
        data = pickle.dumps(model.model_dump())
        await self.redis.set(key, data, ex=self.ttl)

        # Add to provider index
        provider_key = self._make_provider_key(model.provider)
        await self.redis.sadd(provider_key, model.id)

    async def get_model(self, model_id: str) -> Model:
        """Get model by ID."""
        key = self._make_key(model_id)
        data = await self.redis.get(key)
        if not data:
            raise NotFoundError(f"Model {model_id} not found")

        model_data = pickle.loads(data)
        return Model(**model_data)

    async def list_models(self, provider: Optional[str] = None) -> List[Model]:
        """List models, optionally filtered by provider."""
        if provider:
            provider_key = self._make_provider_key(provider)
            model_ids = await self.redis.smembers(provider_key)
            model_ids = [mid.decode() for mid in model_ids]
        else:
            # Get all model keys
            pattern = f"{self.key_prefix}models:*"
            keys = await self.redis.keys(pattern)
            model_ids = [key.decode().split(":")[-1] for key in keys]

        models = []
        for model_id in model_ids:
            try:
                model = await self.get_model(model_id)
                models.append(model)
            except NotFoundError:
                continue

        return models

    async def update_model(self, model: Model) -> None:
        """Update model information."""
        await self.store_model(model)

    async def delete_model(self, model_id: str) -> None:
        """Delete model."""
        key = self._make_key(model_id)
        data = await self.redis.get(key)
        if data:
            model_data = pickle.loads(data)
            model = Model(**model_data)

            # Remove from provider index
            provider_key = self._make_provider_key(model.provider)
            await self.redis.srem(provider_key, model_id)

        await self.redis.delete(key)


# Factory functions
def get_session_repository() -> SessionRepository:
    """Get the configured session repository."""
    settings = get_settings()
    if settings.redis.enabled:
        return RedisSessionRepository()
    else:
        raise RepositoryError("No session repository configured")


def get_vector_repository() -> Optional[VectorRepository]:
    """Get the configured vector repository."""
    settings = get_settings()
    if settings.vector_db.enabled:
        if settings.vector_db.provider == "chromadb":
            return ChromaVectorRepository()
    return None


def get_model_repository() -> ModelRepository:
    """Get the configured model repository."""
    settings = get_settings()
    if settings.redis.enabled:
        return RedisModelRepository()
    else:
        raise RepositoryError("No model repository configured")
