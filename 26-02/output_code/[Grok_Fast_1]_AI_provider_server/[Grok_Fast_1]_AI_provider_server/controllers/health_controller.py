"""
Health check controller.
"""

from fastapi import APIRouter, HTTPException
from datetime import datetime

from services.ai_service import get_ai_service
from dto.api_dto import HealthResponseDto
from config.settings import get_settings


router = APIRouter()


@router.get("/health", response_model=HealthResponseDto)
async def health_check():
    """Health check endpoint."""
    settings = get_settings()
    ai_service = get_ai_service()

    # Check NoAI Code connection (simplified)
    noaicode_status = {
        "connected": True,  # Assume connected for now
        "providers_count": len(settings.enabled_providers),
    }

    # Check Redis
    redis_status = {
        "available": settings.redis.enabled,
        "error": None if settings.redis.enabled else "Disabled",
    }

    # Chat UI availability
    chat_ui_url = "/ui" if settings.chat_ui_enabled else None

    response = HealthResponseDto(
        status="ok",
        noaicode=noaicode_status,
        redis=redis_status,
        chat_ui=chat_ui_url,
        timestamp=datetime.utcnow().isoformat(),
    )

    return response.model_dump()
