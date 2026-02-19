"""Domain enumerations."""
from enum import Enum, auto


class ProviderType(str, Enum):
    OPENCODE = "opencode"
    ZEN = "zen"
    COPILOT = "copilot"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    MISTRAL = "mistral"
    CUSTOM = "custom"


class AuthMethod(str, Enum):
    API_KEY = "api_key"
    BEARER_TOKEN = "bearer_token"
    DEVICE_CODE = "device_code"
    OAUTH_WEB = "oauth_web"
    NO_AUTH = "no_auth"


class ModelStatus(str, Enum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    PREVIEW = "preview"
    DISABLED = "disabled"


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StorageType(str, Enum):
    JSON = "json"
    REDIS = "redis"


class FallbackTrigger(str, Enum):
    AUTH_ERROR = "auth_error"
    RATE_LIMIT = "rate_limit"
    CONNECTION_ERROR = "connection_error"
    TIMEOUT = "timeout"
    CONTEXT_LENGTH = "context_length"
    MODEL_NOT_FOUND = "model_not_found"
    UPSTREAM_ERROR = "upstream_error"
