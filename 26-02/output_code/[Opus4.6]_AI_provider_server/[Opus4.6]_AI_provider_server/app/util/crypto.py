from __future__ import annotations

import hashlib
import secrets


def hash_key(key: str, algorithm: str = "sha256") -> str:
    h = hashlib.new(algorithm)
    h.update(key.encode("utf-8"))
    return h.hexdigest()


def generate_api_key(prefix: str = "sk", length: int = 48) -> str:
    token = secrets.token_urlsafe(length)
    return f"{prefix}-{token}"
