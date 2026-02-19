"""Domain entities (mutable, identity-based)."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .enums import JobStatus, ModelStatus
from .value_objects import RateLimit, TokenUsage


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _new_id() -> str:
    return str(uuid.uuid4())


@dataclass
class ApiKey:
    """API key entity with rate limit and usage tracking."""
    id: str = field(default_factory=_new_id)
    prefix: str = ""
    hashed_key: str = ""
    name: str = "Unnamed Key"
    owner_id: str = "default"
    owner_email: str | None = None
    status: str = "active"
    rate_limit: RateLimit = field(default_factory=RateLimit)
    permissions: dict[str, Any] = field(default_factory=lambda: {
        "models": ["*"],
        "endpoints": ["*"],
        "actions": ["read", "write"],
    })
    created_at: datetime = field(default_factory=_now)
    last_used_at: datetime | None = None
    expires_at: datetime | None = None
    total_requests: int = 0
    total_tokens: int = 0

    def is_active(self) -> bool:
        if self.status != "active":
            return False
        if self.expires_at and self.expires_at < _now():
            return False
        return True

    def record_usage(self, tokens: int = 0) -> None:
        self.total_requests += 1
        self.total_tokens += tokens
        self.last_used_at = _now()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "prefix": self.prefix,
            "hashed_key": self.hashed_key,
            "name": self.name,
            "owner_id": self.owner_id,
            "owner_email": self.owner_email,
            "status": self.status,
            "rate_limit": {
                "requests_per_minute": self.rate_limit.requests_per_minute,
                "tokens_per_minute": self.rate_limit.tokens_per_minute,
                "requests_per_day": self.rate_limit.requests_per_day,
            },
            "permissions": self.permissions,
            "created_at": self.created_at.isoformat(),
            "last_used_at": self.last_used_at.isoformat() if self.last_used_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "total_requests": self.total_requests,
            "total_tokens": self.total_tokens,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ApiKey":
        rl = data.get("rate_limit", {})
        return cls(
            id=data["id"],
            prefix=data.get("prefix", ""),
            hashed_key=data.get("hashed_key", ""),
            name=data.get("name", "Unnamed Key"),
            owner_id=data.get("owner_id", "default"),
            owner_email=data.get("owner_email"),
            status=data.get("status", "active"),
            rate_limit=RateLimit(
                requests_per_minute=rl.get("requests_per_minute", 60),
                tokens_per_minute=rl.get("tokens_per_minute", 100_000),
                requests_per_day=rl.get("requests_per_day", 10_000),
            ),
            permissions=data.get("permissions", {}),
            created_at=datetime.fromisoformat(data["created_at"]) if "created_at" in data else _now(),
            last_used_at=datetime.fromisoformat(data["last_used_at"]) if data.get("last_used_at") else None,
            expires_at=datetime.fromisoformat(data["expires_at"]) if data.get("expires_at") else None,
            total_requests=data.get("total_requests", 0),
            total_tokens=data.get("total_tokens", 0),
        )


@dataclass
class Session:
    """AI conversation session entity."""
    id: str = field(default_factory=_new_id)
    title: str = "New Session"
    provider_id: str | None = None
    model_id: str | None = None
    created_at: datetime = field(default_factory=_now)
    updated_at: datetime = field(default_factory=_now)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "metadata": self.metadata,
        }


@dataclass
class Message:
    """A single message within a session."""
    id: str = field(default_factory=_new_id)
    session_id: str = ""
    role: str = "user"
    content: str = ""
    created_at: datetime = field(default_factory=_now)
    usage: TokenUsage = field(default_factory=TokenUsage)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "role": self.role,
            "content": self.content,
            "created_at": self.created_at.isoformat(),
            "usage": {
                "prompt_tokens": self.usage.prompt_tokens,
                "completion_tokens": self.usage.completion_tokens,
                "total_tokens": self.usage.total_tokens,
            },
            "metadata": self.metadata,
        }


@dataclass
class ModelInfo:
    """Metadata about an AI model from the registry."""
    id: str = ""
    name: str = ""
    provider_id: str = ""
    context_length: int = 8192
    status: ModelStatus = ModelStatus.ACTIVE
    is_free: bool = False
    input_cost_per_token: float = 0.0
    output_cost_per_token: float = 0.0
    capabilities: dict[str, bool] = field(default_factory=dict)
    raw_data: dict[str, Any] = field(default_factory=dict)

    def is_available(self) -> bool:
        return self.status not in (ModelStatus.DEPRECATED, ModelStatus.DISABLED)

    def to_openai_dict(self) -> dict[str, Any]:
        import time
        return {
            "id": f"{self.provider_id}/{self.id}",
            "object": "model",
            "created": int(time.time()),
            "owned_by": self.provider_id,
            "permission": [],
            "root": self.id,
            "parent": None,
        }


@dataclass
class Job:
    """Background job for async AI processing."""
    id: str = field(default_factory=_new_id)
    type: str = "chat"
    status: JobStatus = JobStatus.PENDING
    session_id: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None
    progress: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    created_at: datetime = field(default_factory=_now)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    _subscribers: list[Any] = field(default_factory=list, repr=False)
    _event_counter: int = field(default=0, repr=False)

    def add_progress(self, step: str, message: str, progress: int) -> None:
        self.progress.append({"step": step, "message": message, "progress": progress})
        self._emit("progress", {"step": step, "message": message, "progress": progress})

    def add_delta(self, text: str) -> None:
        self._emit("delta", {"text": text})

    def complete(self, result: dict[str, Any]) -> None:
        self.status = JobStatus.COMPLETED
        self.result = result
        self.completed_at = _now()
        self._emit("done", {"result": result})

    def fail(self, error: str, code: str = "InternalError") -> None:
        self.status = JobStatus.FAILED
        self.error = error
        self.completed_at = _now()
        self._emit("error", {"error": error, "code": code})

    def subscribe(self, callback: Any) -> Any:
        self._subscribers.append(callback)

        def unsubscribe() -> None:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

        return unsubscribe

    def get_events_since(self, last_event_id: int) -> list[dict[str, Any]]:
        return [e for e in self.events if e["id"] > last_event_id]

    def _emit(self, event_type: str, data: dict[str, Any]) -> None:
        self._event_counter += 1
        event = {"id": self._event_counter, "type": event_type, "data": data}
        self.events.append(event)
        for cb in list(self._subscribers):
            try:
                cb(event)
            except Exception:
                pass
