# AI Provider Server - Extension Module
from app.extension.mcp.server import MCPServer, init_mcp, shutdown_mcp, get_mcp_server
from app.extension.agent.skills import AgentSkillsManager, init_agent, shutdown_agent, get_agent_manager
from app.extension.vector_db.client import VectorDBClient, init_vector_db, shutdown_vector_db, get_vector_db_client

__all__ = [
    # MCP
    "MCPServer",
    "init_mcp",
    "shutdown_mcp",
    "get_mcp_server",
    # Agent
    "AgentSkillsManager",
    "init_agent",
    "shutdown_agent",
    "get_agent_manager",
    # Vector DB
    "VectorDBClient",
    "init_vector_db",
    "shutdown_vector_db",
    "get_vector_db_client",
]
