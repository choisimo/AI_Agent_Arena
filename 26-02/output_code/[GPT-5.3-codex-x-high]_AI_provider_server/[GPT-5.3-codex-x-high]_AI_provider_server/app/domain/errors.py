from __future__ import annotations


class DomainError(Exception):
    """Base class for domain-level errors."""


class RegistryError(DomainError):
    """Raised when provider registry configuration is invalid."""


class TopologyConflictError(DomainError):
    """Raised when provider topology has conflicting or invalid constraints."""


class ProviderAuthError(DomainError):
    """Raised when provider authentication material is missing or invalid."""


class ProviderRequestError(DomainError):
    """Raised when upstream provider request fails."""

    def __init__(self, provider_id: str, message: str, status_code: int | None = None):
        super().__init__(message)
        self.provider_id = provider_id
        self.status_code = status_code


class ModelNotFoundError(DomainError):
    """Raised when a model cannot be resolved in the model catalog."""


class AmbiguousModelError(DomainError):
    """Raised when model id is ambiguous across multiple providers."""


class DeprecatedModelError(DomainError):
    """Raised when a deprecated model is requested while disallowed."""


class VectorBackendError(DomainError):
    """Raised when vector backend operations fail."""


class MCPMethodNotFoundError(DomainError):
    """Raised when MCP method is not registered."""
