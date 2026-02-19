"""Structured logging setup."""
from __future__ import annotations

import logging
import sys
from typing import Literal


def setup_logging(
    level: str = "INFO",
    fmt: Literal["json", "console"] = "console",
) -> None:
    """Configure root logger with structured output."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    if fmt == "json":
        try:
            import structlog
            structlog.configure(
                processors=[
                    structlog.contextvars.merge_contextvars,
                    structlog.processors.add_log_level,
                    structlog.processors.TimeStamper(fmt="iso"),
                    structlog.processors.JSONRenderer(),
                ],
                wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
                logger_factory=structlog.PrintLoggerFactory(sys.stdout),
            )
        except ImportError:
            _setup_basic(numeric_level)
    else:
        _setup_basic(numeric_level)


def _setup_basic(level: int) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
    )
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
