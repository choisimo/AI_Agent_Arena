"""
Provider Repository Layer

Handles data persistence and retrieval for providers and models.
"""

import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, desc, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from domains.provider import ModelInfo, ProviderConfig, ProviderTopology, ModelRegistry
from dtos.provider import (
    ProviderCreateRequest,
    ProviderUpdateRequest,
    ModelCreateRequest,
    ModelUpdateRequest,
    ModelListRequest,
    ProviderSyncRequest,
)
from utils.database import get_async_session
from utils.cache import CacheManager
from utils.logger import get_logger

logger = get_logger(__name__)


class ProviderRepository:
    """Repository for provider data operations."""

    def __init__(self, cache_manager: CacheManager):
        self.cache = cache_manager
        self._cache_ttl = 3600  # 1 hour

    async def create_provider(self, provider_data: ProviderCreateRequest) -> ProviderConfig:
        """Create a new provider."""
        async with get_async_session() as session:
            # Check if provider already exists
            existing = await session.execute(
                select(Provider).where(Provider.name == provider_data.name)
            )
            if existing.scalar_one_or_none():
                raise ValueError(f"Provider '{provider_data.name}' already exists")

            # Create provider record
            provider = Provider(
                name=provider_data.name,
                type=provider_data.type.value,
                base_url=provider_data.base_url,
                api_key=provider_data.api_key,
                models_url=provider_data.models_url,
                timeout=provider_data.timeout,
                max_retries=provider_data.max_retries,
                auth_type=provider_data.auth_type.value,
                enabled=provider_data.enabled,
                priority=provider_data.priority,
                rate_limit=provider_data.rate_limit,
                capabilities=[c.value for c in provider_data.capabilities],
                metadata=provider_data.metadata or {},
            )

            session.add(provider)
            await session.commit()
            await session.refresh(provider)

            # Convert to domain model
            domain_provider = self._to_domain_provider(provider)
            
            # Update cache
            await self._cache_provider(domain_provider)
            
            logger.info(f"Created provider: {provider.name}")
            return domain_provider

    async def get_provider(self, name: str) -> Optional[ProviderConfig]:
        """Get provider by name."""
        # Try cache first
        cached = await self.cache.get(f"provider:{name}")
        if cached:
            return ProviderConfig(**cached)

        async with get_async_session() as session:
            result = await session.execute(
                select(Provider).where(Provider.name == name)
            )
            provider = result.scalar_one_or_none()
            
            if provider:
                domain_provider = self._to_domain_provider(provider)
                await self._cache_provider(domain_provider)
                return domain_provider
            
            return None

    async def get_all_providers(self, enabled_only: bool = False) -> List[ProviderConfig]:
        """Get all providers."""
        cache_key = "providers:all" if not enabled_only else "providers:enabled"
        
        # Try cache first
        cached = await self.cache.get(cache_key)
        if cached:
            return [ProviderConfig(**p) for p in cached]

        async with get_async_session() as session:
            query = select(Provider)
            if enabled_only:
                query = query.where(Provider.enabled == True)
            
            query = query.order_by(Provider.priority)
            
            result = await session.execute(query)
            providers = result.scalars().all()
            
            domain_providers = [self._to_domain_provider(p) for p in providers]
            
            # Update cache
            await self.cache.set(
                cache_key,
                [p.__dict__ for p in domain_providers],
                expire=self._cache_ttl
            )
            
            return domain_providers

    async def update_provider(self, name: str, update_data: ProviderUpdateRequest) -> Optional[ProviderConfig]:
        """Update provider."""
        async with get_async_session() as session:
            result = await session.execute(
                select(Provider).where(Provider.name == name)
            )
            provider = result.scalar_one_or_none()
            
            if not provider:
                return None

            # Update fields
            update_dict = update_data.dict(exclude_unset=True)
            for field, value in update_dict.items():
                if hasattr(provider, field):
                    if field == "capabilities" and value:
                        setattr(provider, field, [c.value for c in value])
                    elif field == "auth_type" and value:
                        setattr(provider, field, value.value)
                    else:
                        setattr(provider, field, value)

            provider.updated_at = datetime.utcnow()
            
            await session.commit()
            await session.refresh(provider)

            domain_provider = self._to_domain_provider(provider)
            
            # Update cache
            await self._cache_provider(domain_provider)
            await self._invalidate_provider_list_cache()
            
            logger.info(f"Updated provider: {provider.name}")
            return domain_provider

    async def delete_provider(self, name: str) -> bool:
        """Delete provider."""
        async with get_async_session() as session:
            result = await session.execute(
                select(Provider).where(Provider.name == name)
            )
            provider = result.scalar_one_or_none()
            
            if not provider:
                return False

            # Delete associated models
            await session.execute(
                delete(Model).where(Model.provider_name == name)
            )

            # Delete provider
            await session.delete(provider)
            await session.commit()

            # Update cache
            await self.cache.delete(f"provider:{name}")
            await self._invalidate_provider_list_cache()
            
            logger.info(f"Deleted provider: {name}")
            return True

    async def create_model(self, model_data: ModelCreateRequest) -> ModelInfo:
        """Create a new model."""
        async with get_async_session() as session:
            # Check if model already exists
            existing = await session.execute(
                select(Model).where(Model.id == model_data.id)
            )
            if existing.scalar_one_or_none():
                raise ValueError(f"Model '{model_data.id}' already exists")

            # Verify provider exists
            provider_exists = await session.execute(
                select(Provider).where(Provider.name == model_data.provider)
            )
            if not provider_exists.scalar_one_or_none():
                raise ValueError(f"Provider '{model_data.provider}' not found")

            # Create model record
            model = Model(
                id=model_data.id,
                name=model_data.name,
                provider_name=model_data.provider,
                context_length=model_data.context_length,
                max_tokens=model_data.max_tokens,
                input_cost=model_data.input_cost,
                output_cost=model_data.output_cost,
                capabilities=[c.value for c in model_data.capabilities],
                status=model_data.status.value,
                deprecated=model_data.deprecated,
                deprecation_date=model_data.deprecation_date,
                replacement_model=model_data.replacement_model,
                raw_data=model_data.raw_data or {},
            )

            session.add(model)
            await session.commit()
            await session.refresh(model)

            domain_model = self._to_domain_model(model)
            
            # Update cache
            await self._cache_model(domain_model)
            
            logger.info(f"Created model: {model.id}")
            return domain_model

    async def get_model(self, model_id: str) -> Optional[ModelInfo]:
        """Get model by ID."""
        # Try cache first
        cached = await self.cache.get(f"model:{model_id}")
        if cached:
            return ModelInfo(**cached)

        async with get_async_session() as session:
            result = await session.execute(
                select(Model).where(Model.id == model_id)
            )
            model = result.scalar_one_or_none()
            
            if model:
                domain_model = self._to_domain_model(model)
                await self._cache_model(domain_model)
                return domain_model
            
            return None

    async def list_models(self, request: ModelListRequest) -> Tuple[List[ModelInfo], int]:
        """List models with filters."""
        cache_key = f"models:list:{hash(str(request.dict()))}"
        
        # Try cache first
        cached = await self.cache.get(cache_key)
        if cached:
            return [ModelInfo(**m) for m in cached["models"]], cached["total"]

        async with get_async_session() as session:
            query = select(Model)
            
            # Apply filters
            if request.provider:
                query = query.where(Model.provider_name == request.provider)
            
            if request.capability:
                query = query.where(Model.capabilities.contains([request.capability.value]))
            
            if request.status:
                query = query.where(Model.status == request.status.value)
            
            if not request.include_deprecated:
                query = query.where(Model.deprecated == False)
            
            # Count total
            count_query = select(func.count(Model.id))
            count_query = count_query.where(query.whereclause)
            total_result = await session.execute(count_query)
            total = total_result.scalar()
            
            # Apply pagination
            query = query.offset(request.offset).limit(request.limit)
            query = query.order_by(Model.provider_name, Model.name)
            
            result = await session.execute(query)
            models = result.scalars().all()
            
            domain_models = [self._to_domain_model(m) for m in models]
            
            # Update cache
            cache_data = {
                "models": [m.__dict__ for m in domain_models],
                "total": total
            }
            await self.cache.set(cache_key, cache_data, expire=self._cache_ttl)
            
            return domain_models, total

    async def update_model(self, model_id: str, update_data: ModelUpdateRequest) -> Optional[ModelInfo]:
        """Update model."""
        async with get_async_session() as session:
            result = await session.execute(
                select(Model).where(Model.id == model_id)
            )
            model = result.scalar_one_or_none()
            
            if not model:
                return None

            # Update fields
            update_dict = update_data.dict(exclude_unset=True)
            for field, value in update_dict.items():
                if hasattr(model, field):
                    if field == "capabilities" and value:
                        setattr(model, field, [c.value for c in value])
                    elif field == "status" and value:
                        setattr(model, field, value.value)
                    else:
                        setattr(model, field, value)

            model.updated_at = datetime.utcnow()
            model.last_updated = datetime.utcnow()
            
            await session.commit()
            await session.refresh(model)

            domain_model = self._to_domain_model(model)
            
            # Update cache
            await self._cache_model(domain_model)
            
            logger.info(f"Updated model: {model.id}")
            return domain_model

    async def delete_model(self, model_id: str) -> bool:
        """Delete model."""
        async with get_async_session() as session:
            result = await session.execute(
                select(Model).where(Model.id == model_id)
            )
            model = result.scalar_one_or_none()
            
            if not model:
                return False

            await session.delete(model)
            await session.commit()

            # Update cache
            await self.cache.delete(f"model:{model_id}")
            
            logger.info(f"Deleted model: {model_id}")
            return True

    async def get_models_by_provider(self, provider_name: str) -> List[ModelInfo]:
        """Get all models for a provider."""
        cache_key = f"models:provider:{provider_name}"
        
        # Try cache first
        cached = await self.cache.get(cache_key)
        if cached:
            return [ModelInfo(**m) for m in cached]

        async with get_async_session() as session:
            result = await session.execute(
                select(Model).where(Model.provider_name == provider_name)
                          .order_by(Model.name)
            )
            models = result.scalars().all()
            
            domain_models = [self._to_domain_model(m) for m in models]
            
            # Update cache
            await self.cache.set(
                cache_key,
                [m.__dict__ for m in domain_models],
                expire=self._cache_ttl
            )
            
            return domain_models

    async def get_topology(self) -> ProviderTopology:
        """Get provider topology."""
        providers = await self.get_all_providers()
        topology = ProviderTopology()
        
        for provider in providers:
            topology.add_provider(provider)
        
        return topology

    def _to_domain_provider(self, provider) -> ProviderConfig:
        """Convert ORM model to domain model."""
        from domains.provider import ProviderType, AuthType, ModelCapability
        
        return ProviderConfig(
            name=provider.name,
            type=ProviderType(provider.type),
            base_url=provider.base_url,
            api_key=provider.api_key,
            models_url=provider.models_url,
            timeout=provider.timeout,
            max_retries=provider.max_retries,
            auth_type=AuthType(provider.auth_type),
            enabled=provider.enabled,
            priority=provider.priority,
            rate_limit=provider.rate_limit,
            capabilities={ModelCapability(c) for c in provider.capabilities},
            metadata=provider.metadata,
        )

    def _to_domain_model(self, model) -> ModelInfo:
        """Convert ORM model to domain model."""
        from domains.provider import ModelStatus, ModelCapability
        
        return ModelInfo(
            id=model.id,
            name=model.name,
            provider_name=model.provider_name,
            context_length=model.context_length,
            max_tokens=model.max_tokens,
            input_cost=model.input_cost,
            output_cost=model.output_cost,
            capabilities={ModelCapability(c) for c in model.capabilities},
            status=ModelStatus(model.status),
            deprecated=model.deprecated,
            deprecation_date=model.deprecation_date,
            replacement_model=model.replacement_model,
            raw_data=model.raw_data,
            last_updated=model.last_updated,
        )

    async def _cache_provider(self, provider: ProviderConfig) -> None:
        """Cache provider data."""
        await self.cache.set(
            f"provider:{provider.name}",
            provider.__dict__,
            expire=self._cache_ttl
        )

    async def _cache_model(self, model: ModelInfo) -> None:
        """Cache model data."""
        await self.cache.set(
            f"model:{model.id}",
            model.__dict__,
            expire=self._cache_ttl
        )

    async def _invalidate_provider_list_cache(self) -> None:
        """Invalidate provider list cache."""
        await self.cache.delete("providers:all")
        await self.cache.delete("providers:enabled")


# Database Models (SQLAlchemy)
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, Text, JSON, func
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()


class Provider(Base):
    """Provider table."""
    __tablename__ = "providers"

    name = Column(String(100), primary_key=True)
    type = Column(String(50), nullable=False)
    base_url = Column(String(500))
    api_key = Column(String(500))
    models_url = Column(String(500))
    timeout = Column(Integer, default=120)
    max_retries = Column(Integer, default=3)
    auth_type = Column(String(50), default="api_key")
    enabled = Column(Boolean, default=True)
    priority = Column(Integer, default=100)
    rate_limit = Column(JSON)
    capabilities = Column(JSON, default=list)
    metadata = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_sync = Column(DateTime)


class Model(Base):
    """Model table."""
    __tablename__ = "models"

    id = Column(String(100), primary_key=True)
    name = Column(String(200), nullable=False)
    provider_name = Column(String(100), nullable=False)
    context_length = Column(Integer, nullable=False)
    max_tokens = Column(Integer)
    input_cost = Column(Float, default=0.0)
    output_cost = Column(Float, default=0.0)
    capabilities = Column(JSON, default=list)
    status = Column(String(50), default="active")
    deprecated = Column(Boolean, default=False)
    deprecation_date = Column(DateTime)
    replacement_model = Column(String(100))
    raw_data = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_updated = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        {"schema": "ai_provider"},
    )
