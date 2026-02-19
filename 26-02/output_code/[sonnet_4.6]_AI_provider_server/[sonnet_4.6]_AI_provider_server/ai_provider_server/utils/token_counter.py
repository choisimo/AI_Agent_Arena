"""Simple token estimation utilities (no external tokenizer dependency)."""
from __future__ import annotations

from typing import Any

_CHARS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    """Rough estimate: ~4 characters per token."""
    if not text:
        return 0
    return max(1, len(text) // _CHARS_PER_TOKEN)


def estimate_messages_tokens(messages: list[dict[str, Any]]) -> int:
    """Estimate total tokens across a list of chat messages."""
    total = 0
    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, str):
            total += estimate_tokens(content)
        elif isinstance(content, list):
            for part in content:
                if part.get("type") == "text":
                    total += estimate_tokens(part.get("text", ""))
        total += 4
    return total
