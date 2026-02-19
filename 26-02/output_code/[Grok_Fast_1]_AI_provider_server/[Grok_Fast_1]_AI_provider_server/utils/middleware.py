"""
Middleware for request processing.
"""

from fastapi import Request, HTTPException
from typing import Callable
import time

from config.settings import get_settings


async def extract_session_id(request: Request, call_next):
    """Middleware to extract session ID from headers or query params."""
    session_id = None

    # Check header
    if "X-Session-ID" in request.headers:
        session_id = request.headers["X-Session-ID"]

    # Check query param
    if not session_id and "sessionId" in request.query_params:
        session_id = request.query_params["sessionId"]

    # Set on request state
    request.state.session_id = session_id

    response = await call_next(request)
    return response


async def request_logger(request: Request, call_next):
    """Middleware to log requests."""
    start_time = time.time()

    print(f"[REQUEST] {request.method} {request.url}")

    response = await call_next(request)

    process_time = time.time() - start_time
    print(".2f")

    return response


async def async_handler(request: Request, call_next):
    """Async error handler wrapper."""
    try:
        return await call_next(request)
    except Exception as e:
        print(f"[ERROR] {request.method} {request.url}: {str(e)}")
        raise


def validate_body(schema):
    """Middleware to validate request body."""
    def middleware(request: Request, call_next):
        # In a real implementation, validate against schema
        return call_next(request)
    return middleware


def validate_dto(dto_class):
    """Middleware to validate and parse DTO."""
    async def middleware(request: Request, call_next):
        try:
            if hasattr(request, 'json'):
                data = await request.json()
                dto = dto_class(**data)
                request.dto = dto
            return await call_next(request)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Validation error: {str(e)}")
    return middleware


async def not_found_handler(request: Request, exc: HTTPException):
    """Handle 404 errors."""
    if exc.status_code == 404:
        return {
            "error": "Not Found",
            "code": "NotFound",
            "message": f"The requested resource {request.url.path} was not found",
        }
    return exc


async def openai_error_handler(request: Request, exc: Exception):
    """Handle errors for OpenAI-compatible endpoints."""
    if "/v1/" in str(request.url):
        return {
            "error": {
                "message": str(exc),
                "type": "internal_error",
            }
        }
    return exc


async def authenticate_api_key(request: Request, call_next):
    """Middleware to authenticate API key."""
    settings = get_settings()

    if not settings.auth.enabled:
        return await call_next(request)

    api_key = None

    # Check Authorization header
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        api_key = auth_header[7:]

    # Check query param
    if not api_key:
        api_key = request.query_params.get("api_key")

    if not api_key:
        raise HTTPException(status_code=401, detail="API key required")

    if api_key not in settings.auth.api_keys:
        raise HTTPException(status_code=403, detail="Invalid API key")

    return await call_next(request)


def rate_limit_middleware():
    """Rate limiting middleware."""
    def middleware(request: Request, call_next):
        # In a real implementation, implement rate limiting
        # For now, just pass through
        return call_next(request)
    return middleware


def track_tokens_middleware():
    """Middleware to track token usage."""
    def middleware(request: Request, call_next):
        # In a real implementation, track token usage
        return call_next(request)
    return middleware


async def extract_bearer_token(request: Request, call_next):
    """Extract Bearer token from Authorization header."""
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        request.state.token = auth_header[7:]

    return await call_next(request)
