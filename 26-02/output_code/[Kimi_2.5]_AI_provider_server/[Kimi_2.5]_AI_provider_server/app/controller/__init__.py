# AI Provider Server - Controller Module
from app.controller.openai_controller import router as openai_router
from app.controller.admin_controller import router as admin_router

__all__ = ["openai_router", "admin_router"]
