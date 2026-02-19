from __future__ import annotations

from fastapi import APIRouter

from app.api.controllers.admin_controller import router as admin_router
from app.api.controllers.integration_controller import router as integration_router
from app.api.controllers.mcp_controller import router as mcp_router
from app.api.controllers.openai_controller import router as openai_router
from app.api.controllers.skills_controller import router as skills_router
from app.api.controllers.vector_controller import router as vector_router

api_router = APIRouter()
api_router.include_router(openai_router)
api_router.include_router(admin_router)
api_router.include_router(mcp_router)
api_router.include_router(skills_router)
api_router.include_router(vector_router)
api_router.include_router(integration_router)
