"""AI Provider Server - Modular AI Provider with OpenAI-compatible API.

This package provides:
- OpenAI-compatible API for chat completions
- Modular provider system with plugin architecture
- Model registry with auto-refresh from models.dev
- Session management for conversations
- MCP server integration
- Vector DB abstraction layer
"""

from app.main import app, create_app, run_server

__version__ = "1.0.0"

__all__ = [
    "app",
    "create_app",
    "run_server",
]
