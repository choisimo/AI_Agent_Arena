"""
Utility Functions

Common utilities for the AI Provider Server
"""

import json
import hashlib
import secrets
from typing import Any, Dict, Optional
from datetime import datetime


def generate_id(prefix: str = "", length: int = 16) -> str:
    """Generate a secure random ID"""
    random_part = secrets.token_hex(length // 2)
    return f"{prefix}{random_part}" if prefix else random_part


def estimate_tokens(text: str) -> int:
    """
    Estimate token count for text
    Rough approximation: 1 token ≈ 4 characters for English text
    """
    return len(text) // 4


def format_timestamp(dt: Optional[datetime] = None) -> str:
    """Format datetime to ISO string"""
    if dt is None:
        dt = datetime.utcnow()
    return dt.isoformat()


def safe_json_loads(data: str, default: Any = None) -> Any:
    """Safely parse JSON, return default on error"""
    try:
        return json.loads(data)
    except (json.JSONDecodeError, TypeError):
        return default


def truncate_text(text: str, max_length: int = 100, suffix: str = "...") -> str:
    """Truncate text to max length"""
    if len(text) <= max_length:
        return text
    return text[:max_length - len(suffix)] + suffix


def hash_string(text: str, algorithm: str = "sha256") -> str:
    """Hash a string using specified algorithm"""
    if algorithm == "sha256":
        return hashlib.sha256(text.encode()).hexdigest()
    elif algorithm == "md5":
        return hashlib.md5(text.encode()).hexdigest()
    else:
        raise ValueError(f"Unsupported hash algorithm: {algorithm}")


def sanitize_model_id(model_id: str) -> str:
    """Sanitize model ID, handle provider/model format"""
    # Remove whitespace and convert to lowercase
    model_id = model_id.strip().lower()
    
    # Handle nested slashes (take last part)
    if "/" in model_id:
        parts = model_id.split("/")
        if len(parts) >= 2:
            return f"{parts[0]}/{parts[-1]}"
    
    return model_id


def parse_provider_model(model_id: str) -> tuple:
    """Parse model ID into (provider_id, model_id)"""
    if "/" in model_id:
        parts = model_id.split("/", 1)
        return (parts[0], parts[1])
    return (None, model_id)


def merge_dicts(base: Dict, override: Dict) -> Dict:
    """Deep merge two dictionaries"""
    result = base.copy()
    
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_dicts(result[key], value)
        else:
            result[key] = value
    
    return result


def chunk_list(lst: list, chunk_size: int):
    """Split list into chunks"""
    for i in range(0, len(lst), chunk_size):
        yield lst[i:i + chunk_size]


def retry_with_backoff(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exceptions: tuple = (Exception,)
):
    """Decorator for retry with exponential backoff"""
    import functools
    import asyncio
    
    def decorator(func):
        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            for attempt in range(max_attempts):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    if attempt == max_attempts - 1:
                        raise
                    
                    delay = min(base_delay * (2 ** attempt), max_delay)
                    await asyncio.sleep(delay)
        
        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    if attempt == max_attempts - 1:
                        raise
                    
                    import time
                    delay = min(base_delay * (2 ** attempt), max_delay)
                    time.sleep(delay)
        
        return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper
    
    return decorator


class RateLimiter:
    """Simple rate limiter"""
    
    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests = []
    
    def is_allowed(self) -> bool:
        """Check if request is allowed"""
        import time
        
        now = time.time()
        
        # Remove old requests
        cutoff = now - self.window_seconds
        self.requests = [t for t in self.requests if t > cutoff]
        
        # Check if under limit
        if len(self.requests) < self.max_requests:
            self.requests.append(now)
            return True
        
        return False
