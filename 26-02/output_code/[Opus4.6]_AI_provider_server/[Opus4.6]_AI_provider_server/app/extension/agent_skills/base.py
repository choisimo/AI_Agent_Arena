from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any

logger = logging.getLogger(__name__)


class AgentSkill(ABC):
    """Base class for extensible agent skills.

    Skills are modular capabilities that can be dynamically
    registered and invoked by AI agents.

    Example:
        class WebSearchSkill(AgentSkill):
            @property
            def name(self) -> str:
                return "web_search"

            @property
            def description(self) -> str:
                return "Search the web for information"

            def input_schema(self) -> dict:
                return {"type": "object", "properties": {"query": {"type": "string"}}}

            async def execute(self, params):
                return {"results": [...]}
    """

    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        ...

    @abstractmethod
    def input_schema(self) -> dict[str, Any]:
        ...

    @abstractmethod
    async def execute(self, params: dict[str, Any]) -> Any:
        ...

    @property
    def enabled(self) -> bool:
        return True


class SkillRegistry:
    """Registry for agent skills with discovery and execution."""

    def __init__(self) -> None:
        self._skills: dict[str, AgentSkill] = {}

    def register(self, skill: AgentSkill) -> None:
        if skill.name in self._skills:
            logger.warning("Overwriting skill: %s", skill.name)
        self._skills[skill.name] = skill
        logger.info("Skill registered: %s", skill.name)

    def unregister(self, name: str) -> bool:
        return self._skills.pop(name, None) is not None

    def get(self, name: str) -> AgentSkill | None:
        return self._skills.get(name)

    def list_all(self) -> list[dict[str, Any]]:
        return [
            {
                "name": s.name,
                "description": s.description,
                "enabled": s.enabled,
                "input_schema": s.input_schema(),
            }
            for s in self._skills.values()
        ]

    async def execute(self, name: str, params: dict[str, Any]) -> Any:
        skill = self._skills.get(name)
        if not skill:
            raise ValueError(f"Skill not found: {name}")
        if not skill.enabled:
            raise ValueError(f"Skill is disabled: {name}")
        return await skill.execute(params)


_registry_instance: SkillRegistry | None = None


def get_skill_registry() -> SkillRegistry:
    global _registry_instance
    if _registry_instance is None:
        _registry_instance = SkillRegistry()
    return _registry_instance
