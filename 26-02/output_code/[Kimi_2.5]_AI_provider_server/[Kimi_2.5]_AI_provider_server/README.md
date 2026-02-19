# AI Provider Server

OpenAI-compatible API server with multi-provider support, auto-updating models, and extensible architecture.

## Features

- **Multi-Provider Support**: Connect to multiple AI providers (OpenAI, Anthropic, GitHub Copilot, etc.)
- **OpenAI-Compatible API**: Drop-in replacement for OpenAI API (`/v1/chat/completions`, `/v1/models`)
- **Auto-Updating Models**: Automatic model discovery and deprecation prevention
- **Provider Topology**: Smart provider fallback chains and conflict prevention
- **MVC Architecture**: Clean separation of concerns (Controller, Service, Repository, Domain, DTO)
- **Extensible**: MCP, Agent skills, and Vector DB integrations
- **No Hardcoded Values**: All configuration via files or environment variables

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Start server
python -m app.main
```

## Configuration

Create `config.yaml`:

```yaml
server:
  host: "0.0.0.0"
  port: 8080
  debug: false

providers:
  - id: "opencode"
    name: "OpenCode Zen"
    base_url: "https://opencode.ai/zen/v1"
    api_base: "/v1"
    auth:
      type: "api_key"
      api_key: "public"
    priority: 1

model_filter:
  exclude_deprecated: true
  supported_modalities: ["text", "vision"]

cache:
  type: "memory"
  ttl: 3600

mcp:
  enabled: true
  server_name: "ai-provider-mcp"

agent:
  enabled: true
  max_iterations: 50

vector_db:
  enabled: false
  type: "chroma"
```

Or use environment variables:

```bash
export AI_SERVER_HOST=0.0.0.0
export AI_SERVER_PORT=8080
export AI_PROVIDERS='[{"id": "opencode", "base_url": "https://opencode.ai/zen/v1", "auth": {"type": "api_key", "api_key": "public"}}]'
```

## API Endpoints

### OpenAI-Compatible

| Method | Endpoint                 | Description              |
|--------|--------------------------|--------------------------|
| GET    | `/v1/models`             | List available models    |
| POST   | `/v1/chat/completions`   | Chat completions         |

### Admin

| Method | Endpoint                   | Description              |
|--------|----------------------------|--------------------------|
| GET    | `/admin/health`            | Health check             |
| GET    | `/admin/ready`             | Readiness check          |
| GET    | `/admin/providers`         | List providers           |
| GET    | `/admin/models`            | List all models          |
| POST   | `/admin/models/refresh`    | Force refresh models     |
| GET    | `/admin/config`            | Get configuration        |

## Authentication Types

- `api_key`: Simple API key authentication
- `oauth`: OAuth2 client credentials flow
- `device_code`: OAuth2 device code flow
- `basic`: HTTP Basic authentication
- `none`: No authentication

## Architecture

```text
AI_provider_server/
├── app/
│   ├── controller/      # API endpoints (FastAPI routes)
│   ├── service/         # Business logic
│   ├── repository/      # Data access layer
│   ├── domain/          # Domain models
│   ├── dto/             # Request/response DTOs
│   ├── providers/       # Provider connection management
│   ├── extension/       # MCP, Agent, Vector DB
│   ├── config/          # Configuration management
│   └── utils/           # Utilities
├── tests/               # Test suite
├── requirements.txt     # Dependencies
└── README.md           # This file
```

## Provider Topology

Providers can be configured with:

- **Priority**: Higher priority providers are preferred
- **Fallback Chain**: Auto-fallback to other providers on failure
- **Exclusive Models**: Models only available from specific providers
- **Shared Models**: Models available across multiple providers

## License

MIT
