"""Controller layer: FastAPI routers."""
from .health import router as health_router
from .chat import router as chat_router
from .sessions import router as sessions_router
from .openai_compat import router as openai_router
from .admin import router as admin_router
from .providers import router as providers_router

__all__ = [
    "health_router",
    "chat_router",
    "sessions_router",
    "openai_router",
    "admin_router",
    "providers_router",
]
