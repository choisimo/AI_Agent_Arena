from __future__ import annotations


class AppError(Exception):
    pass


class ConfigError(AppError):
    pass


class AuthError(AppError):
    def __init__(self, message: str, status_code: int = 401):
        super().__init__(message)
        self.status_code = status_code


class ForbiddenError(AppError):
    def __init__(self, message: str = "Forbidden", status_code: int = 403):
        super().__init__(message)
        self.status_code = status_code


class NotFoundError(AppError):
    def __init__(self, message: str = "Not found", status_code: int = 404):
        super().__init__(message)
        self.status_code = status_code


class UpstreamError(AppError):
    def __init__(self, message: str, status_code: int = 502, detail: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail


class ModelNotFoundError(NotFoundError):
    pass


class ModelAmbiguousError(AppError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class ModelDeprecatedError(AppError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code
