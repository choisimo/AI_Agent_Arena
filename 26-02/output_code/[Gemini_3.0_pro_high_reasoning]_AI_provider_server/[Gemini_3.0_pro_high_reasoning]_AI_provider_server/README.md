# AI Provider Server

A modular, extensible AI provider gateway server with OpenAI-compatible API.

## Features

- **OpenAI Compatible API**: Drop-in replacement for OpenAI SDKs.
- **Multi-Provider Support**: Easily add and configure different AI providers (OpenAI, Anthropic, Local LLMs, etc.).
- **Smart Routing**: Topology-aware routing with weighted load balancing.
- **Dynamic Model Management**: Automatic fetching and updating of model definitions (pricing, capabilities, status).
- **Modular Architecture**: Clean MVC separation (Controllers, Services, Repositories/Domain).
- **Type Safety**: Built with Python 3.10+ and Pydantic for robust data validation.

## Structure

```text
AI_provider_server/
├── app/
│   ├── controllers/    # API Endpoints
│   ├── core/           # Configuration & Logging
│   ├── models/         # Domain Models & DTOs
│   ├── providers/      # Provider Abstractions & Implementations
│   └── services/       # Business Logic (Routing, Model Mgmt)
├── Dockerfile
├── pyproject.toml
└── README.md
```

## Setup

1. **Install Dependencies**:

   ```bash
   pip install .
   ```

2. **Configuration**:
   Copy `.env.example` to `.env` and set your provider API keys.

   ```bash
   cp .env.example .env
   ```

3. **Run Server**:

   ```bash
   uvicorn app.main:app --reload
   ```

## Adding a New Provider

1. Create a new file in `app/providers/impl/`.
2. Inherit from `BaseProvider`.
3. Implement `get_models`, `chat_completion`, etc.
4. Register it in `app/services/provider_registry.py`.

## Environment Variables

See `app/core/config.py` for all available settings. Keys are case-insensitive.

- `OPENAI_API_KEY`: API Key for OpenAI provider.
- `MODELS_DEV_URL`: URL to fetch model definitions.
