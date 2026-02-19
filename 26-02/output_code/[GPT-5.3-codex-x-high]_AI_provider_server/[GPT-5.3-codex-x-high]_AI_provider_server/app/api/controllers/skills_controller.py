from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import get_container
from app.container import AppContainer
from app.dto.skills_dto import SkillInvokeRequest

router = APIRouter(prefix="/skills", tags=["Agent Skills"])


@router.get("")
async def list_skills(
    container: AppContainer = Depends(get_container),
) -> dict:
    if not container.settings.agent_skills_enabled:
        raise HTTPException(status_code=404, detail="Agent skills are disabled")

    skills = container.agent_skills_service.list_skills()
    return {
        "object": "list",
        "data": [skill.model_dump() for skill in skills],
    }


@router.post("/invoke")
async def invoke_skill(
    request: SkillInvokeRequest,
    container: AppContainer = Depends(get_container),
) -> dict:
    if not container.settings.agent_skills_enabled:
        raise HTTPException(status_code=404, detail="Agent skills are disabled")

    result = await container.agent_skills_service.invoke(request.name, request.payload)
    return {
        "skill": request.name,
        "result": result,
    }
