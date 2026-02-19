"""Abstract repository interfaces (Dependency Inversion Principle)."""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..domain.entities import ApiKey, Job
from ..domain.enums import JobStatus


class ApiKeyRepository(ABC):
    """Abstract interface for API key persistence."""

    @abstractmethod
    async def save(self, key: ApiKey) -> ApiKey:
        ...

    @abstractmethod
    async def find_by_id(self, key_id: str) -> ApiKey | None:
        ...

    @abstractmethod
    async def find_by_hash(self, hashed_key: str) -> ApiKey | None:
        ...

    @abstractmethod
    async def list_all(self, owner_id: str | None = None) -> list[ApiKey]:
        ...

    @abstractmethod
    async def delete(self, key_id: str) -> bool:
        ...

    @abstractmethod
    async def update_last_used(self, key_id: str) -> None:
        ...

    @abstractmethod
    async def increment_usage(self, key_id: str, tokens: int = 0) -> None:
        ...


class JobRepository(ABC):
    """Abstract interface for background job management."""

    @abstractmethod
    def create(self, job: Job) -> Job:
        ...

    @abstractmethod
    def get(self, job_id: str) -> Job | None:
        ...

    @abstractmethod
    def list_jobs(
        self,
        status: JobStatus | None = None,
        limit: int = 50,
    ) -> list[Job]:
        ...

    @abstractmethod
    def update_status(self, job_id: str, status: JobStatus) -> None:
        ...

    @abstractmethod
    def complete(self, job_id: str, result: dict) -> None:
        ...

    @abstractmethod
    def fail(self, job_id: str, error: str, code: str = "InternalError") -> None:
        ...
