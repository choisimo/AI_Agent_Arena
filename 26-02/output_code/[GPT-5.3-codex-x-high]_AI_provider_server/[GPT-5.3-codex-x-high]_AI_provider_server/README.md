# AI Provider Server

`AI_provider_server`는 `noaicode-serve`, `noaicode-backend`, `opencode-zen-proxy`의 패턴을 참고해 재구성한 **모듈식 Python 백엔드**입니다.

핵심 목표:

- Provider 연결 방식을 통합 (`url`, `api key`, `device code`, `web auth`)
- OpenAI Compatible SDK 백엔드 서버 제공 (`/v1/models`, `/v1/chat/completions`)
- 모델 카탈로그 자동 최신화 및 deprecated 모델 차단
- MCP, Agent Skills, 타 서버 연동(Integration Relay), Vector DB 확장 구조 반영
- MVC 계층 기반 유지보수 구조

## 구조 (MVC + 확장 레이어)

```text
AI_provider_server/
  app/
    api/                  # Controller / Router / Error handlers
    config/               # Settings
    container.py          # Dependency composition root
    domain/               # Domain models / contracts / errors
    dto/                  # Request / Response DTO
    infrastructure/       # HTTP clients, vector adapters
    repositories/         # Registry/catalog persistence layer
    services/             # Business logic layer
    main.py               # FastAPI entrypoint
  config/
    provider-registry.example.json
    integration-targets.example.json
  .env.example
  pyproject.toml
```

## 주요 기능

1. **Provider Topology Validation**
   - zone/priority slot 충돌 경고
   - dependency 누락 및 cycle 검증
   - base_url 중복 충돌 리스크 경고

2. **모델 최신화 + Deprecated 방지**
   - startup refresh + 주기적 background refresh
   - 캐시 TTL 기반 모델 조회
   - deprecated 모델 요청 시 차단(`AI_PROVIDER_ALLOW_DEPRECATED_MODELS=false`)
   - 모델 ID 중복 시 provider prefix 강제 (`provider/model`)

3. **OpenAI Compatible API**
   - `GET /v1/models`
   - `GET /v1/models/{model_id}`
   - `POST /v1/chat/completions` (stream 포함)

4. **MCP / Skills / Integration / Vector**
   - `POST /mcp` (JSON-RPC style)
   - `GET /skills`, `POST /skills/invoke`
   - `GET /integrations`, `POST /integrations/{target_id}/relay`
   - `POST /vector/upsert`, `POST /vector/search`

## 빠른 시작

```bash
cd AI_provider_server
cp .env.example .env

# pyproject 기반 설치
pip install -e .

# 서버 실행
ai-provider-server
```

## 필수 설정

최소한 아래 둘 중 하나는 반드시 설정해야 합니다.

- `AI_PROVIDER_PROVIDER_REGISTRY_PATH`
- `AI_PROVIDER_PROVIDER_REGISTRY_JSON`

예시 파일은 아래에 제공됩니다.

- `config/provider-registry.example.json`
- `config/integration-targets.example.json`

## 인증 방식 (Provider)

`provider.auth.type` 지원값:

- `none`
- `api_key`
- `device_code`
- `web_auth`

인증 정보는 모두 **환경변수 참조**(`*_env`)로만 처리되며, 코드에 하드코딩하지 않습니다.

## API 엔드포인트 요약

- OpenAI Compatible
  - `GET /v1/models`
  - `GET /v1/models/{model_id}`
  - `POST /v1/chat/completions`
- Admin
  - `GET /admin/health`
  - `GET /admin/ready`
  - `POST /admin/models/refresh`
  - `GET /admin/providers`
  - `GET /admin/topology`
- MCP
  - `POST /mcp`
- Agent Skills
  - `GET /skills`
  - `POST /skills/invoke`
- Vector
  - `POST /vector/upsert`
  - `POST /vector/search`
- Integrations
  - `GET /integrations`
  - `POST /integrations/{target_id}/relay`

## 모델 소스 업데이트 전략

Provider별 `models_source`로 최신 모델 정보를 유연하게 반영합니다.

- `provider_endpoint`: provider의 `/models` 직접 조회
- `http_json`: 외부 JSON 카탈로그(`models.dev` 등) 조회
- `static`: 고정 payload 사용

추가 provider가 생기면 `config/provider-registry*.json`만 확장하면 됩니다.
