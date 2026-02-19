from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ModelInfo:
    provider_id: str
    model_id: str
    name: str
    status: str = "active"
    context_length: int | None = None
    capabilities: dict[str, bool] = field(default_factory=dict)
    is_free: bool | None = None
    input_cost: float | None = None
    output_cost: float | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return f"{self.provider_id}/{self.model_id}"

    def to_openai_model(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "object": "model",
            "created": int(time.time()),
            "owned_by": self.provider_id,
            "permission": [],
            "root": self.model_id,
            "parent": None,
        }
