"""
Agent Skills extension: pluggable skill modules for AI agents.
Skills are registered and invoked by name, enabling modular capability expansion.
"""
from .base import BaseSkill, SkillResult
from .registry import SkillRegistry, get_skill_registry

__all__ = ["BaseSkill", "SkillResult", "SkillRegistry", "get_skill_registry"]
