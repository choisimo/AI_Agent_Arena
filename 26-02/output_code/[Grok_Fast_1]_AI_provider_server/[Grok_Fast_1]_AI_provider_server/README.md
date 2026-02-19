# AI Provider Server

A modular, extensible Python backend server that provides OpenAI-compatible API with support for multiple AI providers, MCP (Model Context Protocol), and advanced features like session management, streaming, and vector database integration.

## Features

- **OpenAI-Compatible API**: Drop-in replacement for OpenAI API with `/v1/chat/completions`, `/v1/models`, `/v1/responses`
- **Multi-Provider Support**: OpenAI, Anthropic Claude, Google Gemini, GitHub Copilot, and extensible provider system
- **MCP Support**: Model Context Protocol integration for tool calling and resource access
- **Session Management**: Persistent chat sessions with Redis backend
- **Streaming Support**: Real-time streaming responses for better UX
- **Provider Topology**: Intelligent provider failover and priority management
- **Authentication**: API key authentication with admin controls
- **Extensible Architecture**: Plugin system for adding new providers, tools, and integrations
- **Vector Database**: Optional ChromaDB integration for embeddings and semantic search
- **MVC Architecture**: Clean separation of concerns with controllers, services, repositories, and DTOs

## Architecture

```
AI_provider_server/
├── controllers/          # API endpoints (FastAPI routers)
├── services/            # Business logic layer
├── repositories/        # Data persistence layer
├── domain/             # Domain models and entities
├── dto/                # Data transfer objects
├── adapters/           # Provider adapters
├── config/             # Configuration management
├── utils/              # Utilities and middleware
└── mcp/                # MCP-specific implementations
```

## Quick Start

1. **Install dependencies:**
   ```bash
   cd AI_provider_server
   pip install -r requirements.txt
   ```

2. **Configure environment:**
   ```bash
   cp .env.example .env
   # Edit .env with your API keys and settings
   ```

3. **Run the server:**
   ```bash
   python main.py
   ```

The server will start on `http://localhost:8000`

## Configuration

Environment variables (see `.env.example`):

### Server
- `AI_PROVIDER_HOST`: Server host (default: 0.0.0.0)
- `AI_PROVIDER_PORT`: Server port (default: 8000)
- `AI_PROVIDER_DEBUG`: Debug mode (default: false)

### Providers
Configure API keys for each provider:
- `OPENAI_API_KEY`: OpenAI API key
- `ANTHROPIC_API_KEY`: Anthropic API key
- `GOOGLE_API_KEY`: Google AI API key
- `GITHUB_COPILOT_DEVICE_CODE`: GitHub Copilot device code

### Storage
- `AI_PROVIDER_REDIS_ENABLED`: Enable Redis for sessions (default: true)
- `AI_PROVIDER_VECTOR_DB_ENABLED`: Enable vector database (default: false)

### Features
- `AI_PROVIDER_MCP_ENABLED`: Enable MCP support (default: true)
- `AI_PROVIDER_MODEL_AUTO_UPDATE_ENABLED`: Auto-update model info (default: true)

## API Endpoints

### Health & System
- `GET /health` - Health check
- `GET /docs` - API documentation

### Chat
- `POST /chat` - Primary chat endpoint with session management
- `POST /v1/chat/completions` - OpenAI-compatible chat completions
- `POST /v1/responses` - OpenAI responses API

### Models
- `GET /v1/models` - List available models
- `GET /v1/models/{model}` - Get model information

### Sessions
- `GET /sessions` - List sessions
- `POST /sessions` - Create session
- `GET /sessions/{id}` - Get session
- `DELETE /sessions/{id}` - Delete session
- `POST /sessions/{id}/prompt` - Send prompt to session

### MCP
- `POST /mcp` - MCP server endpoint
- `GET /mcp/tools` - List MCP tools
- `POST /mcp/tools/{tool}/call` - Call MCP tool
- `GET /mcp/resources` - List MCP resources

### Admin
- `GET /admin/health` - Detailed health check
- `POST /admin/models/refresh` - Force model refresh
- `GET /admin/config` - Get configuration

## Provider Management

### Adding New Providers

1. Create a new adapter in `adapters/`:
```python
from adapters.provider_adapter import ProviderAdapter

class MyProviderAdapter(ProviderAdapter):
    async def authenticate(self) -> bool:
        # Implement authentication
        pass

    async def list_models(self) -> List[Model]:
        # Implement model listing
        pass

    async def chat_completion(self, request, model) -> ChatResponse:
        # Implement chat completion
        pass
```

2. Register in `adapters/provider_adapter.py`:
```python
def create_adapter(provider: Provider) -> ProviderAdapter:
    if provider.type == "my_provider":
        return MyProviderAdapter(provider)
    # ... existing providers
```

3. Configure in settings:
```python
providers = {
    "my_provider": ProviderConfig(
        type="my_provider",
        api_key="...",
        models=["model1", "model2"],
    )
}
```

## MCP Integration

The server supports MCP for tool calling and resource access:

### Tools
- `chat_completion`: Perform AI chat completion
- `list_models`: List available models

### Resources
- `ai://models`: Available AI models
- `ai://providers`: Configured providers

## Development

### Running Tests
```bash
pytest
```

### Code Style
```bash
ruff check .
ruff format .
```

### Adding New Features

1. **Controllers**: Add new API endpoints in `controllers/`
2. **Services**: Implement business logic in `services/`
3. **Repositories**: Add data persistence in `repositories/`
4. **DTOs**: Define request/response schemas in `dto/`

## Security

- API key authentication for all endpoints
- Admin master key for sensitive operations
- No hardcoded credentials (all via environment variables)
- Provider topology prevents conflicts and ensures failover

## Extensibility

The architecture supports:
- **Agent Skills**: Add custom tools and capabilities
- **Vector DB**: Semantic search and RAG capabilities
- **Other Servers**: Integration with external services
- **Custom Providers**: Easy addition of new AI providers
- **Middleware**: Custom request processing and authentication

## License

This project is part of the AI-server suite and follows the same licensing terms.
