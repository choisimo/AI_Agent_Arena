from abc import ABC, abstractmethod
from typing import Dict, Any, List
from pydantic import BaseModel

class SkillResult(BaseModel):
    success: bool
    data: Any
    message: str = ""

class BaseSkill(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        pass

    @property
    @abstractmethod
    def parameters(self) -> Dict[str, Any]:
        """JSON Schema for parameters"""
        pass

    @abstractmethod
    async def execute(self, **kwargs) -> SkillResult:
        pass
