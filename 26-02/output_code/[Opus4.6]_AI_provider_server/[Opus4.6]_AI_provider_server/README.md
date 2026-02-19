# AI Provider Server

Modular AI Provider Server — OpenAI-compatible backend with multi-provider support, auto-updating model registry, and extensible architecture.

## Architecture

```
app/
├── config/          # Pydantic Settings (all env vars, zero hardcoding)
├── domain/          # Entities, enums, exceptions (pure domain logic)
├── dto/             # Request/response data transfer objects
├── repository/      # Data access: model registry, provider registry, stores
├── service/         # Business logic: AI, provider chain, session, auth, model
├── controller/      # HTTP route handlers (FastAPI routers)
├── adapter/         # External system adapters (OpenCode, Zen, Copilot, generic)
├── middleware/      # Cross-cutting: auth, rate limiting, error handling, logging
├── extension/       # Pluggable modules
│   ├── mcp/         # Model Context Protocol server
│   ├── agent_skills/# Extensible agent skill framework
│   └── vector_db/   # Vector DB integration (ChromaDB, etc.)
└── util/            # Token counting, streaming, crypto
```

### MVC Mapping

| Layer | Role |
|-------|------|
| **Controller** | HTTP endpoints, request routing |
| **Service** | Business logic, orchestration |
| **Repository** | Data access, caching, persistence |
| **Domain** | Entities, value objects, enums |
| **DTO** | Request/response transformation |
| **Adapter** | External provider communication |
| **Middleware** | Cross-cutting concerns |
| **Extension** | Pluggable modules (MCP, skills, vector DB) |

## Features

- **Multi-Provider Support**: OpenCode, Zen (free models), GitHub Copilot, generic OpenAI-compatible
- **OpenAI-Compatible API**: `/v1/chat/completions`, `/v1/responses`, `/v1/models`
- **Auto-Updating Model Registry**: Fetches from `models.dev`, blocks deprecated models
- **Provider Topology Isolation**: Each provider has unique namespace, no model ID conflicts
- **Multiple Auth Methods**: API key, device code, web auth, OAuth2, public
- **Extensible**: MCP server, agent skills framework, vector DB integration
- **No Hardcoded Config**: All settings via environment variables with `pydantic-settings`
- **Streaming Support**: SSE streaming for both Chat Completions and Responses API

## Quick Start

```bash
cd AI_provider_server

# Install
pip install -e .

# Copy and configure environment
cp .env.example .env

# Run
ai-provider-server
# or
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Docker

```bash
docker build -t ai-provider-server .
docker run -p 8000:8000 --env-file .env ai-provider-server
```

## API Endpoints

### OpenAI Compatible (`/v1`)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/v1/models` | List available models |
| GET | `/v1/models/{id}` | Get model details |
| POST | `/v1/chat/completions` | Chat completion (streaming supported) |
| POST | `/v1/responses` | Responses API (streaming supported) |

### Chat (`/chat`)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/chat` | Auto-chat with session management |

### Sessions (`/sessions`)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/sessions` | List sessions |
| POST | `/sessions` | Create session |
| GET | `/sessions/{id}` | Get session |
| DELETE | `/sessions/{id}` | Delete session |
| POST | `/sessions/{id}/abort` | Abort session |
| GET | `/sessions/{id}/messages` | Get messages |

### Admin (`/admin`)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/admin/models` | List all models with details |
| POST | `/admin/models/refresh` | Force refresh model registry |
| GET | `/admin/providers` | List providers |
| GET | `/admin/config` | Get SDK config |
| GET | `/admin/agents` | Get agents |
| POST | `/admin/keys` | Create API key |
| GET | `/admin/keys` | List API keys |
| DELETE | `/admin/keys/{id}` | Delete API key |
| POST | `/admin/keys/{id}/revoke` | Revoke API key |

### System

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/ready` | Readiness check |

## Provider Configuration

### OpenCode (NoAICode Serve)
```env
OPENCODE_ENABLED=true
OPENCODE_BASE_URL=http://noaicode:7012
```

### Zen Free Models
```env
ZEN_ENABLED=true
ZEN_API_BASE=https://opencode.ai/zen/v1
ZEN_API_KEY=public
```

### GitHub Copilot
```env
COPILOT_ENABLED=true
COPILOT_AUTH_TYPE=device_code  # or: api_key, web_auth, oauth2
COPILOT_TOKEN=your-token
```

### Generic OpenAI-Compatible
```env
GENERIC_PROVIDER_ENABLED=true
GENERIC_PROVIDER_NAME=my-provider
GENERIC_PROVIDER_API_BASE=https://api.example.com/v1
GENERIC_PROVIDER_API_KEY=sk-...
GENERIC_PROVIDER_MODELS=model-a,model-b
```

## Model Registry

The server automatically fetches model information from `models.dev` and:
- Caches models with configurable TTL (default: 1 hour)
- Filters deprecated models to prevent usage
- Supports force-refresh via `/admin/models/refresh`
- Provides model capabilities (text, vision, audio, tool_call, reasoning)

## Extensions

### MCP (Model Context Protocol)
```env
MCP_ENABLED=true
MCP_HTTP_PATH=/mcp
```

### Vector DB (RAG)
```env
VECTOR_DB_ENABLED=true
VECTOR_DB_PROVIDER=chroma
```

### Agent Skills
Register custom skills programmatically:
```python
from app.extension.agent_skills import AgentSkill, get_skill_registry

class MySkill(AgentSkill):
    @property
    def name(self): return "my_skill"
    @property
    def description(self): return "Does something useful"
    def input_schema(self): return {"type": "object", "properties": {"query": {"type": "string"}}}
    async def execute(self, params): return {"result": "..."}

registry = get_skill_registry()
registry.register(MySkill())
```

## Example Usage

```bash
# List models
curl http://localhost:8000/v1/models

# Chat completion
curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-4o",
    "messages": [{"role": "user", "content": "Hello!"}]
  }'

# Streaming
curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-4o",
    "messages": [{"role": "user", "content": "Hello!"}],
    "stream": true
  }'

# Auto-chat
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello!", "title": "My Chat"}'
```

## Migration from Previous Architecture

| Old Component | New Equivalent |
|---------------|---------------|
| `noaicode-serve` | Still used as upstream (OpenCode adapter connects to it) |
| `noaicode-backend/src/index.js` | `app/main.py` + controllers |
| `noaicode-backend/src/config/env.js` | `app/config/settings.py` |
| `noaicode-backend/src/adapters/` | `app/adapter/opencode_adapter.py` |
| `noaicode-backend/src/services/` | `app/service/` |
| `noaicode-backend/src/dtos/` | `app/dto/` |
| `noaicode-backend/src/middlewares/` | `app/middleware/` |
| `noaicode-backend/src/routes/` | `app/controller/` |
| `noaicode-backend/src/utils/` | `app/util/` |
| `noaicode-backend/src/mcp/` | `app/extension/mcp/` |
| `opencode-zen-proxy/` | `app/adapter/zen_adapter.py` + `app/repository/model_registry.py` |
