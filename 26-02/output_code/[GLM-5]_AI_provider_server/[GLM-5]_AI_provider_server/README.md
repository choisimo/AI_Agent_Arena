# AI Provider Server

Modular AI Provider Server with OpenAI-compatible API, MCP support, and extensible architecture.

## Features

- **OpenAI-Compatible API**: Full compatibility with OpenAI SDK and tools
- **Modular Provider System**: Plugin architecture for easy provider addition
- **Model Registry**: Auto-refresh from models.dev with deprecation tracking
- **Session Management**: Conversation persistence and context handling
- **MCP Server Integration**: Model Context Protocol support for AI agents
- **Vector DB Abstraction**: Pluggable vector database interface
- **MVC Architecture**: Clean separation of concerns for maintainability

## Architecture

```
app/
├── config/          # Configuration management
├── domain/          # Domain entities (Provider, Model, Session)
├── dto/             # Data Transfer Objects
├── repository/      # Data access layer
├── service/         # Business logic layer
├── controller/      # API endpoints
├── providers/       # Provider plugins (OpenAI, OpenCode, etc.)
├── sdk/             # OpenAI-compatible client SDK
├── mcp/             # MCP server implementation
├── vectordb/        # Vector database abstraction
└── utils/           # Utilities and helpers
```

## Quick Start

```bash
cd AI_provider_server

# Install dependencies
pip install -e .

# Run server
ai-provider
```

## API Endpoints

### OpenAI Compatible

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/v1/models` | List available models |
| GET | `/v1/models/{model_id}` | Get model info |
| POST | `/v1/chat/completions` | Chat completion (streaming supported) |

### Session Management

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/sessions` | Create session |
| GET | `/api/sessions` | List sessions |
| GET | `/api/sessions/{id}` | Get session |
| POST | `/api/sessions/{id}/prompt` | Send prompt |
| DELETE | `/api/sessions/{id}` | Delete session |

### Admin

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/admin/health` | Health check |
| GET | `/admin/ready` | Readiness check |
| POST | `/admin/models/refresh` | Force model refresh |
| GET | `/admin/providers` | List providers |

## Configuration

Copy `.env.example` to `.env` and configure:

```bash
# Server
SERVER_HOST=0.0.0.0
SERVER_PORT=8080

# Providers
PROVIDER_OPENAI_API_KEY=sk-...
PROVIDER_OPENCODE_API_KEY=public

# Model Registry
MODEL_REFRESH_INTERVAL=3600
MODEL_AUTO_REFRESH=true
```

## Provider Plugin System

Add new providers by implementing `BaseProvider`:

```python
from app.providers.base import BaseProvider, ChatRequest, ChatResponse

class MyProvider(BaseProvider):
    provider_id = "my-provider"
    provider_name = "My Provider"
    
    async def chat(self, request: ChatRequest) -> ChatResponse:
        # Implementation
        ...
    
    async def get_models(self) -> list[ProviderModel]:
        # Return available models
        ...
```

## SDK Usage

```python
from app.sdk import AIProviderClient

async with AIProviderClient() as client:
    # List models
    models = await client.list_models()
    
    # Chat completion
    response = await client.chat_completion(
        model="opencode/gpt-5-nano",
        messages=[{"role": "user", "content": "Hello!"}],
    )
    print(response.choices[0].message.content)
```

## MCP Integration

Run as MCP server for AI agent integration:

```python
from app.mcp import run_mcp_server

await run_mcp_server()
```

Available MCP tools:
- `list_models`: List available AI models
- `chat`: Send chat message to AI model
- `get_model_info`: Get detailed model information

## Vector DB Integration

```python
from app.vectordb import InMemoryVectorDB, Document

db = InMemoryVectorDB()
await db.create_collection("embeddings")

await db.insert("embeddings", [
    Document(id="1", content="Hello", embedding=[0.1, 0.2, ...])
])

results = await db.search("embeddings", query_embedding, top_k=5)
```

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Type checking
mypy app

# Linting
ruff check app
```

## License

MIT
