"""
Agent Skills Extension

Implements agent capabilities for:
- Multi-step task execution
- Tool use and reasoning
- Iterative problem solving
"""

from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
import asyncio


class AgentStatus(Enum):
    """Agent execution status"""
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    ERROR = "error"


@dataclass
class AgentTask:
    """Agent task definition"""
    id: str
    description: str
    steps: List[Dict[str, Any]] = field(default_factory=list)
    max_iterations: int = 50
    current_iteration: int = 0
    status: AgentStatus = AgentStatus.IDLE
    result: Optional[str] = None
    error: Optional[str] = None


@dataclass
class AgentSkill:
    """Agent skill definition"""
    name: str
    description: str
    parameters: Dict[str, Any]
    handler: Callable


class AgentSkillsManager:
    """Manager for agent skills"""
    
    def __init__(self):
        self.skills: Dict[str, AgentSkill] = {}
        self.tasks: Dict[str, AgentTask] = {}
        self._lock = asyncio.Lock()
    
    def register_skill(
        self,
        name: str,
        description: str,
        parameters: Dict[str, Any],
        handler: Callable
    ):
        """Register a skill"""
        self.skills[name] = AgentSkill(
            name=name,
            description=description,
            parameters=parameters,
            handler=handler
        )
    
    async def execute_task(
        self,
        task_id: str,
        description: str,
        tools: List[str],
        max_iterations: int = 50
    ) -> AgentTask:
        """Execute an agent task"""
        task = AgentTask(
            id=task_id,
            description=description,
            max_iterations=max_iterations
        )
        
        async with self._lock:
            self.tasks[task_id] = task
        
        task.status = AgentStatus.RUNNING
        
        try:
            for i in range(max_iterations):
                task.current_iteration = i + 1
                
                # Execute one step
                step_result = await self._execute_step(task, tools)
                task.steps.append(step_result)
                
                # Check if task is complete
                if step_result.get("done"):
                    task.status = AgentStatus.COMPLETED
                    task.result = step_result.get("result")
                    break
                
                await asyncio.sleep(0.1)  # Brief pause between steps
            
            else:
                # Max iterations reached
                task.status = AgentStatus.COMPLETED
                task.result = "Maximum iterations reached"
        
        except Exception as e:
            task.status = AgentStatus.ERROR
            task.error = str(e)
        
        return task
    
    async def _execute_step(
        self,
        task: AgentTask,
        available_tools: List[str]
    ) -> Dict[str, Any]:
        """Execute a single agent step"""
        # Get AI response for next action
        from app.service.ai_service import get_ai_service
        ai_service = get_ai_service()
        
        # Build prompt with context
        context = self._build_context(task)
        
        result = await ai_service.chat(
            message=context,
            system_prompt=f"""You are an AI agent. You have access to these tools: {', '.join(available_tools)}.
Think step by step and decide what action to take next.
Respond in JSON format with 'thought', 'action', and 'done' fields."""
        )
        
        response_text = result["response"].get("text", "")
        
        # Parse response
        try:
            import json
            parsed = json.loads(response_text)
            return {
                "thought": parsed.get("thought", ""),
                "action": parsed.get("action", {}),
                "done": parsed.get("done", False),
                "result": parsed.get("result"),
            }
        except json.JSONDecodeError:
            return {
                "thought": response_text,
                "action": {},
                "done": False,
                "result": None,
            }
    
    def _build_context(self, task: AgentTask) -> str:
        """Build context for agent"""
        context_parts = [
            f"Task: {task.description}",
            f"Iteration: {task.current_iteration}/{task.max_iterations}",
            "",
            "Previous steps:",
        ]
        
        for i, step in enumerate(task.steps[-5:], 1):
            context_parts.append(f"Step {i}: {step.get('thought', 'N/A')}")
        
        context_parts.append("\nWhat should you do next?")
        
        return "\n".join(context_parts)
    
    def get_task(self, task_id: str) -> Optional[AgentTask]:
        """Get task by ID"""
        return self.tasks.get(task_id)
    
    def list_tasks(self) -> List[AgentTask]:
        """List all tasks"""
        return list(self.tasks.values())


# Global manager instance
_agent_manager: Optional[AgentSkillsManager] = None


async def init_agent():
    """Initialize agent skills"""
    global _agent_manager
    _agent_manager = AgentSkillsManager()
    
    # Register built-in skills
    _register_search_skill()
    _register_code_skill()


async def shutdown_agent():
    """Shutdown agent skills"""
    global _agent_manager
    _agent_manager = None


def get_agent_manager() -> Optional[AgentSkillsManager]:
    """Get agent manager instance"""
    return _agent_manager


def _register_search_skill():
    """Register search skill"""
    if not _agent_manager:
        return
    
    async def search_handler(query: str) -> Dict:
        """Search for information"""
        # Placeholder implementation
        return {"query": query, "results": []}
    
    _agent_manager.register_skill(
        name="search",
        description="Search for information on a topic",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"}
            },
            "required": ["query"]
        },
        handler=search_handler
    )


def _register_code_skill():
    """Register code execution skill"""
    if not _agent_manager:
        return
    
    async def code_handler(code: str, language: str = "python") -> Dict:
        """Execute code"""
        # Placeholder implementation
        return {
            "language": language,
            "code": code,
            "output": "Code execution not implemented"
        }
    
    _agent_manager.register_skill(
        name="code",
        description="Execute code in various languages",
        parameters={
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Code to execute"},
                "language": {"type": "string", "description": "Programming language"}
            },
            "required": ["code"]
        },
        handler=code_handler
    )
