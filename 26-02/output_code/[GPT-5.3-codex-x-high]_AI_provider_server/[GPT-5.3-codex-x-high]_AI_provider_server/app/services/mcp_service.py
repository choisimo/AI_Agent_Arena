from __future__ import annotations

from typing import Any

from app.domain.errors import MCPMethodNotFoundError, RegistryError
from app.dto.openai_dto import ChatCompletionRequest
from app.services.agent_skills_service import AgentSkillsService
from app.services.model_catalog_service import ModelCatalogService
from app.services.openai_gateway_service import OpenAIGatewayService
from app.services.provider_registry_service import ProviderRegistryService


class MCPService:
    """Minimal MCP-style JSON-RPC method dispatch service."""

    def __init__(
        self,
        model_catalog_service: ModelCatalogService,
        provider_registry_service: ProviderRegistryService,
        openai_gateway_service: OpenAIGatewayService,
        agent_skills_service: AgentSkillsService,
    ):
        self._model_catalog_service = model_catalog_service
        self._provider_registry_service = provider_registry_service
        self._openai_gateway_service = openai_gateway_service
        self._agent_skills_service = agent_skills_service

    async def handle(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if method == "mcp.ping":
            return {"status": "ok"}
        if method == "mcp.tools.list":
            return {"tools": self._tools()}
        if method == "mcp.tools.call":
            return await self._call_tool(params or {})

        raise MCPMethodNotFoundError(f"Unknown MCP method: {method}")

    def _tools(self) -> list[dict[str, str]]:
        return [
            {"name": "models.list", "description": "List active non-deprecated models"},
            {"name": "models.refresh", "description": "Force refresh model catalog"},
            {"name": "providers.list", "description": "List enabled provider topology"},
            {"name": "topology.report", "description": "Get provider topology validation report"},
            {"name": "chat.completions", "description": "Run OpenAI-compatible chat completion"},
            {"name": "skills.list", "description": "List registered agent skills"},
            {"name": "skills.invoke", "description": "Invoke an agent skill"},
        ]

    async def _call_tool(self, payload: dict[str, Any]) -> dict[str, Any]:
        tool_name = payload.get("name")
        arguments = payload.get("arguments")
        if not isinstance(tool_name, str) or not tool_name.strip():
            raise RegistryError("mcp.tools.call requires a non-empty tool name")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise RegistryError("mcp.tools.call.arguments must be a JSON object")

        tool_name = tool_name.strip()

        if tool_name == "models.list":
            models = await self._openai_gateway_service.list_models()
            return {"data": models, "count": len(models)}

        if tool_name == "models.refresh":
            snapshot = await self._model_catalog_service.refresh(force=True)
            active_models = snapshot.active_models(include_deprecated=False)
            return {
                "refreshed_at": snapshot.refreshed_at.isoformat(),
                "total_models": len(snapshot.models),
                "active_models": len(active_models),
                "source_errors": snapshot.source_errors,
            }

        if tool_name == "providers.list":
            providers = self._provider_registry_service.list_enabled_providers()
            return {
                "providers": [provider.model_dump() for provider in providers],
                "count": len(providers),
            }

        if tool_name == "topology.report":
            report = self._provider_registry_service.get_topology_report(
                force_reload=bool(arguments.get("force_reload", False))
            )
            return report.model_dump()

        if tool_name == "chat.completions":
            request = ChatCompletionRequest.model_validate(arguments)
            if request.stream:
                raise RegistryError("MCP chat.completions only supports stream=false")
            response = await self._openai_gateway_service.chat_completions(request)
            return {"response": response}

        if tool_name == "skills.list":
            skills = self._agent_skills_service.list_skills()
            return {"skills": [skill.model_dump() for skill in skills]}

        if tool_name == "skills.invoke":
            skill_name = arguments.get("name")
            if not isinstance(skill_name, str) or not skill_name.strip():
                raise RegistryError("skills.invoke requires 'name' in arguments")
            skill_payload = arguments.get("payload")
            if skill_payload is None:
                skill_payload = {}
            if not isinstance(skill_payload, dict):
                raise RegistryError("skills.invoke payload must be a JSON object")
            result = await self._agent_skills_service.invoke(skill_name.strip(), skill_payload)
            return {"result": result}

        raise MCPMethodNotFoundError(f"Unknown MCP tool: {tool_name}")
