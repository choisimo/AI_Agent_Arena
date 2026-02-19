# AI Provider Server

Modular, extensible AI provider server with OpenAI-compatible API.

## Architecture

```
AI_provider_server/
├── ai_provider_server/
│   ├── config/           # pydantic-settings (no hardcoded values)
│   ├── domain/           # entities, value objects, enums, exceptions
│   ├── repository/       # abstract interfaces + JSON/in-memory implementations
│   ├── providers/        # topology-aware multi-provider connectors
│   │   ├── base.py       # abstract BaseProvider
│   │   ├── opencode.py   # OpenCode/NoAICode session-based provider
│   │   ├── zen.py        # OpenCode Zen (free models)
│   │   ├── copilot.py    # GitHub Copilot (device code / bearer token)
│   │   ├── openai_provider.py
│   │   ├── anthropic_provider.py
│   │   ├── google_provider.py
│   │   ├── mistral_provider.py
│   │   ├── custom_provider.py  # self-hosted OpenAI-compatible
│   │   ├── registry.py   # live model metadata from models.dev
│   │   ├── topology.py   # conflict detection & validation
│   │   ├── chain.py      # Chain-of-Responsibility fallback
│   │   └── factory.py    # builds chain from settings
│   ├── services/         # business logic
│   │   ├── ai_service.py
│   │   ├── session_service.py
│   │   ├── provider_resolver.py
│   │   ├── auth_service.py
│   │   └── rate_limit_service.py
│   ├── dto/              # Pydantic v2 request/response schemas
│   ├── controllers/      # FastAPI routers
│   │   ├── health.py
│   │   ├── chat.py
│   │   ├── sessions.py
│   │   ├── openai_compat.py   # /v1/chat/completions, /v1/responses, /v1/models
│   │   ├── admin.py
│   │   └── providers.py
│   ├── middleware/       # auth, error handling, logging
│   ├── mcp/              # MCP server integration
│   ├── extensions/
│   │   ├── vector_db/    # Qdrant / Chroma connector stubs
│   │   └── agent_skills/ # pluggable skill registry
│   └── main.py           # app factory + lifespan
├── pyproject.toml
├── .env.example
└── Dockerfile
```

## Quick Start

```bash
cp .env.example .env
# Edit .env with your provider credentials

pip install -e .
ai-provider-server
```

## Provider Configuration

All providers are configured via environment variables. No hardcoded values.

### OpenCode / NoAICode (session-based)
```env
OPENCODE_BASE_URL=http://noaicode:7012
```

### OpenCode Zen (free models)
```env
ZEN_API_BASE=https://opencode.ai/zen/v1
ZEN_API_KEY=public
```

### GitHub Copilot (device code flow)
```env
COPILOT_TOKEN=<oauth-token>
# Leave COPILOT_TOKEN empty to trigger device code flow at first use
```

### OpenAI
```env
OPENAI_API_KEY=sk-...
OPENAI_API_BASE=https://api.openai.com/v1
```

### Anthropic
```env
ANTHROPIC_API_KEY=sk-ant-...
```

### Google Gemini
```env
GOOGLE_API_KEY=AIza...
```

### Mistral
```env
MISTRAL_API_KEY=...
```

### Custom / Self-hosted (Ollama, vLLM, LM Studio)
```env
CUSTOM_PROVIDER_NAME=ollama
CUSTOM_API_BASE=http://localhost:11434/v1
CUSTOM_API_KEY=ollama
```

## Provider Topology & Fallback Chain

```env
# Ordered list: first = primary, rest = fallback
PROVIDER_CHAIN=opencode,zen,openai,anthropic,google,mistral,custom

# Which errors trigger fallback to next provider
PROVIDER_FALLBACK_ON=auth_error,rate_limit,connection_error
```

The topology validator at startup detects:
- Duplicate provider IDs
- URL/port collisions between providers
- Missing required credentials

## API Endpoints

### OpenAI-Compatible
- `POST /v1/chat/completions` - Chat completions (streaming supported)
- `POST /v1/responses` - Responses API (streaming supported)
- `GET /v1/models` - List available models

### Chat
- `POST /chat` - Auto-session chat (streaming supported)

### Sessions
- `GET /sessions` - List sessions
- `POST /sessions` - Create session
- `GET /sessions/{id}` - Get session
- `DELETE /sessions/{id}` - Delete session
- `POST /sessions/{id}/abort` - Abort session
- `GET /sessions/{id}/messages` - Get messages
- `POST /sessions/{id}/prompt` - Send prompt

### Providers
- `GET /providers` - List providers
- `GET /providers/models` - List available models
- `POST /providers/models/refresh` - Refresh model registry

### Admin (requires ADMIN_MASTER_KEY)
- `POST /admin/keys` - Create API key
- `GET /admin/keys` - List API keys
- `GET /admin/keys/{id}` - Get API key
- `DELETE /admin/keys/{id}` - Revoke API key
- `POST /admin/models/refresh` - Force refresh model registry
- `GET /admin/models` - List all models (including deprecated)
- `GET /admin/providers` - Provider topology summary

### System
- `GET /health` - Health check
- `GET /ready` - Readiness check
- `GET /ping` - Ping

## Authentication

```env
AUTH_ENABLED=false           # Set true to require API keys
ADMIN_MASTER_KEY=<secret>    # Required for /admin/* endpoints
```

Generate admin key:
```bash
openssl rand -hex 32
```

## MCP Integration

```env
MCP_ENABLED=true
MCP_HTTP_PATH=/mcp
```

Install MCP support:
```bash
pip install 'ai-provider-server[mcp]'
```

## Vector DB (optional)

```env
VECTOR_DB_ENABLED=true
VECTOR_DB_TYPE=qdrant
VECTOR_DB_URL=http://localhost:6333
VECTOR_DB_COLLECTION=ai_provider
```

Install:
```bash
pip install 'ai-provider-server[vectordb]'
```

## Model Registry

Models are fetched from [models.dev](https://models.dev) at startup and cached.
Deprecated models are automatically filtered to prevent accidental use.

```env
MODELS_DEV_URL=https://models.dev/api.json
MODELS_CACHE_TTL=3600
```

Force refresh via API:
```bash
curl -X POST http://localhost:8080/providers/models/refresh
```

## Docker

```bash
docker build -t ai-provider-server .
docker run -p 8080:8080 --env-file .env ai-provider-server
```
