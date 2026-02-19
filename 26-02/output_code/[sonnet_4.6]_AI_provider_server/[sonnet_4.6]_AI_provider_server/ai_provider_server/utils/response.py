"""Standard response envelope helpers."""
from __future__ import annotations

from typing import Any


def ok(data: Any, meta: dict | None = None) -> dict:
    result: dict[str, Any] = {"data": data}
    if meta:
        result["meta"] = meta
    return result


def created(data: Any) -> dict:
    return {"data": data}


def listed(items: Any, meta: dict | None = None) -> dict:
    result: dict[str, Any] = {"data": items}
    if meta:
        result["meta"] = meta
    return result


def action_response(action: str, resource_id: str) -> dict:
    return {"data": {"action": action, "id": resource_id}}


def error_response(message: str, code: str = "InternalError", details: Any = None) -> dict:
    result: dict[str, Any] = {"error": message, "code": code}
    if details is not None:
        result["details"] = details
    return result
