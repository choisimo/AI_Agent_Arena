"""
Provider Chain: Chain-of-Responsibility pattern for AI provider fallback.
Iterates through providers in topology order, falling back on configured errors.
"""
from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from ..config import get_settings
from ..domain.enums import FallbackTrigger
from ..domain.exceptions import AllProvidersFailedError
from .base import BaseProvider, ProviderResponse
from .topology import ProviderTopology

logger = logging.getLogger(__name__)


@dataclass
class AttemptRecord:
    provider_id: str
    error: str
    error_type: str
    trigger: FallbackTrigger | None
    duration_ms: int
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ProviderChain:
    """
    Executes a chat completion request across a chain of providers.
    Falls back to the next provider when a configured trigger error occurs.
    """

    def __init__(self, topology: ProviderTopology) -> None:
        self._topology = topology
        settings = get_settings()
        self._fallback_triggers = settings.provider_topology.fallback_triggers

    async def execute(
        self,
        messages: list[dict[str, Any]],
        model: str,
        stream: bool = False,
        **kwargs: Any,
    ) -> tuple[ProviderResponse | AsyncGenerator[str, None], str, list[AttemptRecord]]:
        """
        Execute chat completion with automatic fallback.

        Returns:
            (response, provider_id, attempts)
        """
        providers = self._topology.get_available()
        if not providers:
            raise AllProvidersFailedError([])

        attempts: list[AttemptRecord] = []
        last_error: Exception | None = None

        for i, provider in enumerate(providers):
            start_ms = _now_ms()
            try:
                logger.debug(
                    f"[CHAIN] Attempt {i + 1}/{len(providers)}: {provider.provider_id}"
                )
                result = await provider.chat_completions(
                    messages=messages,
                    model=model,
                    stream=stream,
                    **kwargs,
                )
                logger.info(
                    f"[CHAIN] {provider.provider_id} succeeded in {_now_ms() - start_ms}ms"
                )
                return result, provider.provider_id, attempts

            except Exception as exc:
                duration = _now_ms() - start_ms
                trigger = provider.classify_error(exc)
                last_error = exc

                attempt = AttemptRecord(
                    provider_id=provider.provider_id,
                    error=str(exc),
                    error_type=type(exc).__name__,
                    trigger=trigger,
                    duration_ms=duration,
                )
                attempts.append(attempt)

                logger.warning(
                    f"[CHAIN] {provider.provider_id} failed after {duration}ms: "
                    f"{type(exc).__name__}: {exc}"
                )

                next_provider = providers[i + 1] if i + 1 < len(providers) else None
                if not next_provider:
                    logger.error("[CHAIN] No more providers to try.")
                    break

                if not self._should_fallback(provider, exc):
                    logger.error(
                        f"[CHAIN] Error is not a fallback trigger, stopping chain."
                    )
                    raise exc

                logger.info(
                    f"[CHAIN] Falling back to {next_provider.provider_id}"
                )

        raise AllProvidersFailedError(
            [
                {
                    "provider_id": a.provider_id,
                    "error": a.error,
                    "error_type": a.error_type,
                    "trigger": a.trigger.value if a.trigger else None,
                    "duration_ms": a.duration_ms,
                    "timestamp": a.timestamp,
                }
                for a in attempts
            ]
        )

    def _should_fallback(self, provider: BaseProvider, exc: Exception) -> bool:
        trigger = provider.classify_error(exc)
        if trigger is None:
            return False
        return trigger.value in self._fallback_triggers


def _now_ms() -> int:
    from datetime import datetime, timezone
    return int(datetime.now(timezone.utc).timestamp() * 1000)
