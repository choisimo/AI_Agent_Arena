"""In-memory job repository with pub/sub event support."""
from __future__ import annotations

import threading
from collections import OrderedDict
from datetime import datetime, timezone

from ..domain.entities import Job
from ..domain.enums import JobStatus
from .interfaces import JobRepository


class InMemoryJobRepository(JobRepository):
    """Thread-safe in-memory job store with TTL-based eviction."""

    MAX_JOBS = 1000
    JOB_TTL_SECONDS = 3600

    def __init__(self) -> None:
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._lock = threading.Lock()

    def create(self, job: Job) -> Job:
        with self._lock:
            self._evict_old_jobs()
            self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def list_jobs(
        self,
        status: JobStatus | None = None,
        limit: int = 50,
    ) -> list[Job]:
        jobs = list(self._jobs.values())
        if status:
            jobs = [j for j in jobs if j.status == status]
        return sorted(jobs, key=lambda j: j.created_at, reverse=True)[:limit]

    def update_status(self, job_id: str, status: JobStatus) -> None:
        job = self._jobs.get(job_id)
        if job:
            job.status = status
            if status == JobStatus.RUNNING and not job.started_at:
                job.started_at = datetime.now(timezone.utc)

    def complete(self, job_id: str, result: dict) -> None:
        job = self._jobs.get(job_id)
        if job:
            job.complete(result)

    def fail(self, job_id: str, error: str, code: str = "InternalError") -> None:
        job = self._jobs.get(job_id)
        if job:
            job.fail(error, code)

    def _evict_old_jobs(self) -> None:
        if len(self._jobs) < self.MAX_JOBS:
            return
        now = datetime.now(timezone.utc)
        to_delete = []
        for job_id, job in self._jobs.items():
            if job.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
                age = (now - job.created_at).total_seconds()
                if age > self.JOB_TTL_SECONDS:
                    to_delete.append(job_id)
        for job_id in to_delete:
            del self._jobs[job_id]
        while len(self._jobs) >= self.MAX_JOBS:
            self._jobs.popitem(last=False)
