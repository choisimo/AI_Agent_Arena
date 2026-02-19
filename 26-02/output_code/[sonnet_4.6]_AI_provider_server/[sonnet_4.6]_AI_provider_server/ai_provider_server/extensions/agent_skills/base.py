"""Abstract Agent Skill interface."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SkillResult:
    success: bool
    output: str
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class BaseSkill(ABC):
    """
    Abstract base for agent skills.
    Skills are discrete capabilities that can be invoked by name.
    Examples: web_search, code_execution, file_read, calculator.
    """

    name: str
    description: str
    input_schema: dict[str, Any] = {}

    @abstractmethod
    async def execute(self, arguments: dict[str, Any]) -> SkillResult:
        """Execute the skill with the given arguments."""
        ...

    def to_tool_schema(self) -> dict[str, Any]:
        """Return MCP/OpenAI tool schema for this skill."""
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }
