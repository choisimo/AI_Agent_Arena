"""Repository factory: creates the correct implementation based on config."""
from __future__ import annotations

from functools import lru_cache

from ..config import get_settings
from ..domain.enums import StorageType
from .interfaces import ApiKeyRepository, JobRepository
from .job_store import InMemoryJobRepository
from .json_storage import JsonApiKeyRepository


@lru_cache(maxsize=1)
def create_api_key_repository() -> ApiKeyRepository:
    settings = get_settings()
    storage_type = settings.storage.type
    if storage_type == StorageType.JSON:
        return JsonApiKeyRepository(settings.storage.path)
    raise NotImplementedError(f"Storage type '{storage_type}' is not yet implemented.")


@lru_cache(maxsize=1)
def create_job_repository() -> JobRepository:
    return InMemoryJobRepository()
