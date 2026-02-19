from __future__ import annotations

import hashlib
import secrets
import string
from dataclasses import dataclass


_KEY_ALPHABET = string.ascii_letters + string.digits


@dataclass(frozen=True)
class GeneratedApiKey:
    key: str
    prefix: str
    hashed_key: str


def generate_api_key(prefix_len: int = 8, secret_len: int = 32) -> GeneratedApiKey:
    prefix = "".join(secrets.choice(_KEY_ALPHABET) for _ in range(prefix_len))
    secret_part = "".join(secrets.choice(_KEY_ALPHABET) for _ in range(secret_len))
    key = f"aips_{prefix}_{secret_part}"
    return GeneratedApiKey(key=key, prefix=prefix, hashed_key=hash_api_key(key))


def hash_api_key(value: str) -> str:
    h = hashlib.sha256()
    h.update(value.encode("utf-8"))
    return h.hexdigest()
