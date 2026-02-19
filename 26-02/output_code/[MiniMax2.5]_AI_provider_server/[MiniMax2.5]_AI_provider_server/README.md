# AI Provider Server

Multi-provider AI gateway with OpenAI-compatible API.

## Features

- **Multi-Provider Support**: OpenAI, Anthropic, Azure OpenAI, OpenCode Zen, GitHub Copilot
- **OpenAI-Compatible API**: `/v1/chat/completions`, `/v1/models`
- **Auto Model Refresh**: Automatic model list updates with deprecation tracking
- **MVC Architecture**: Clean separation of concerns
- **MCP Integration**: Model Context Protocol support
- **Vector DB Support**: Qdrant, Pinecone, In-Memory
- **Provider Topology**: Conflict prevention and fallback management

## Quick Start

```bash
cd AI_provider_server
pip install -e .

python -m src.main
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/v1/models` | List available models |
| GET | `/v1/models/{model_id}` | Get model info |
| POST | `/v1/chat/completions` | Chat completion |
| GET | `/admin/health` | Health check |
| POST | `/admin/models/refresh` | Force refresh models |
| GET | `/admin/providers` | List providers |

## Configuration

See `.env.example` for environment variables.

## Architecture

```
src/
├── config.py           # Configuration management
├── main.py             # Application entry point
├── controller/         # API controllers
│   ├── openai_controller.py
│   └── admin_controller.py
├── service/            # Business logic
│   ├── provider_service.py
│   └── model_service.py
├── domain/             # Domain models
│   └── provider/
│       ├── base.py
│       ├── implementations.py
│       ├── factory.py
│       └── registry.py
├── dto/                # Data transfer objects
└── integrations/       # Extensions
    ├── mcp/
    ├── vector_db/
    └── topology/
```
