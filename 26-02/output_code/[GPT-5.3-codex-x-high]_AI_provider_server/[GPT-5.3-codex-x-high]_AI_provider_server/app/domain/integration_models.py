from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class IntegrationTarget(BaseModel):
    id: str
    base_url: str
    enabled: bool = True
    timeout_seconds: float | None = None

    auth_type: str = "none"
    api_key_env: str | None = None
    auth_header: str = "Authorization"
    auth_scheme: str | None = "Bearer"

    default_headers: dict[str, str] = Field(default_factory=dict)

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Integration target id cannot be empty")
        return cleaned

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith("http://") and not cleaned.startswith("https://"):
            raise ValueError("Integration target base_url must start with http:// or https://")
        return cleaned

    @field_validator("auth_type")
    @classmethod
    def _validate_auth_type(cls, value: str) -> str:
        normalized = value.strip().lower()
        allowed = {"none", "api_key"}
        if normalized not in allowed:
            raise ValueError(f"auth_type must be one of: {', '.join(sorted(allowed))}")
        return normalized
