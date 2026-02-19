from __future__ import annotations

from urllib.parse import urljoin


def join_url(base: str, path: str) -> str:
    if not base.endswith("/"):
        base = base + "/"
    return urljoin(base, path.lstrip("/"))
