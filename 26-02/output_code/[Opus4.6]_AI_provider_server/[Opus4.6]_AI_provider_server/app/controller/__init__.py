from app.controller.health_controller import router as health_router
from app.controller.openai_controller import router as openai_router
from app.controller.chat_controller import router as chat_router
from app.controller.session_controller import router as session_router
from app.controller.admin_controller import router as admin_router

__all__ = [
    "health_router",
    "openai_router",
    "chat_router",
    "session_router",
    "admin_router",
]
