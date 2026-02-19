# AI Provider Server

FastAPI-based modular provider gateway that exposes an OpenAI-compatible API and keeps its model list up to date (via `models.dev`) to reduce accidental usage of deprecated models.

## Endpoints

- `GET /v1/models`
- `GET /v1/models/{model_id}`
- `POST /v1/chat/completions`
- `POST /v1/responses`

Admin:

- `GET /admin/health`
- `GET /admin/ready`
- `POST /admin/models/refresh`
- `GET /admin/providers`
- `GET /admin/api-keys`
- `POST /admin/api-keys`
- `POST /admin/api-keys/{key_id}/revoke`
- `POST /admin/providers/{provider_id}/device-code/start`
- `POST /admin/providers/{provider_id}/device-code/poll`

## Configuration

All configuration is provided via `.env` + YAML files.

- `.env.example` shows all environment variables.
- `config/providers.yaml` defines provider topology.
- `config/secrets.yaml` defines secret references (values can be `${ENV:VAR_NAME}` to avoid hardcoding secrets).

## Quick start

```bash
cd AI_provider_server
pip install -e .

# copy env
cp .env.example .env

ai-provider-server
```

## API key authentication

- Set `AIPS_AUTH_ENABLED=true`
- Create an admin key: set `AIPS_ADMIN_MASTER_KEY=...`
- Create API keys via `/admin/api-keys` (header `x-admin-key: <ADMIN_MASTER_KEY>`)
- Use generated API keys via `Authorization: Bearer <API_KEY>` for `/v1/*`

## Device-code auth (optional)

Providers can be configured with `auth.type: device_code` and will store tokens in `AIPS_TOKEN_STORE_PATH`.

Flow:

1. `POST /admin/providers/{provider_id}/device-code/start` (admin)
2. User completes verification in browser using returned `verification_uri` and `user_code`
3. `POST /admin/providers/{provider_id}/device-code/poll` until success

After a token is stored, requests routed to that provider will use the stored bearer token.
