"""Agent Skill Registry: register and invoke skills by name."""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from .base import BaseSkill, SkillResult

logger = logging.getLogger(__name__)


class SkillRegistry:
    """
    Central registry for agent skills.
    Skills are registered by name and can be invoked dynamically.
    """

    def __init__(self) -> None:
        self._skills: dict[str, BaseSkill] = {}

    def register(self, skill: BaseSkill) -> None:
        if skill.name in self._skills:
            logger.warning(f"Skill '{skill.name}' is being overwritten.")
        self._skills[skill.name] = skill
        logger.info(f"Skill registered: {skill.name}")

    def get(self, name: str) -> BaseSkill | None:
        return self._skills.get(name)

    def list_skills(self) -> list[dict[str, Any]]:
        return [s.to_tool_schema() for s in self._skills.values()]

    async def invoke(self, name: str, arguments: dict[str, Any]) -> SkillResult:
        skill = self.get(name)
        if not skill:
            return SkillResult(
                success=False,
                output="",
                error=f"Skill '{name}' not found.",
            )
        try:
            return await skill.execute(arguments)
        except Exception as exc:
            logger.error(f"Skill '{name}' execution failed: {exc}")
            return SkillResult(success=False, output="", error=str(exc))


@lru_cache(maxsize=1)
def get_skill_registry() -> SkillRegistry:
    return SkillRegistry()
