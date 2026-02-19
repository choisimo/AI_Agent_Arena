# [Opus4.6] AI Provider Server — 코드 리뷰 & 분석

## 1) 프로젝트 개요

- 목적: OpenAI 호환 API + 다중 제공자 라이팅
- 특징(코드 기준):
 - 환경 변수 기반 공급자 구성 로드(레지스트리)
 - models.dev 기반 ModelRegistry(캐시/Deprecated 핀핑)
 - AuthService(API 키 발급/검증) + RateLimitMiddleware
 - MCP 확장명에 포함된 형식

## 2) 기술 스택/런타임

- Python `>=3.11`
- FastAPI + 유비콘
- 설정: `pydantic-settings` 조합형(`app/config/settings.py`)
- 규칙: 표준 로깅

## 3) 엔트리포인트/라이프사이클

- `app/main.py`
 - 수명:
    - Provider registry를 settings 기반으로 로딩
    - Model registry `refresh()` 시도(실패해도 retry 가능하게 warning)
    - Auth enabled면 AuthService 초기화
    - 다양한 기능 상태를 로그로 출력
 - 미들웨어 일정:
    - CORS
    - RequestLoggingMiddleware
    - RateLimitMiddleware
  - 라우터:
    - health/openai/chat/session/admin
 - 확장:
    - MCP enabled면 `MCPExtension.register(app)`

## 4) 공급자 레지스트리 설계

- `app/repository/provider_registry.py`
 - 설정 기반으로 공급자를 구성:
    - `opencode` (noaicode-serve upstream)
    - `zen` (public/free model)
    - `github-copilot` (device_code/web_auth/oauth2 등)
    - generic openai-compatible
 - 공급자 목록의 우선 순위 순으로 전환하여 활성 공급자 제공

**평가**

- "코드 끼워맞춤 발견"보다는 "설정 조합"에 가깝지만, 실제 운영에서는 예측 가능성이 높은 방식입니다.

## 5) Model Registry(models.dev)

- `app/repository/model_registry.py`
 - models.dev에서 provider/model를 위한 dict에 저장
 - TTL멕(`cache_ttl`)
 - 키는 `provider/model`을(를) 기본적으로 사용합니다.
 - 목적을 위해 베어모델 id도 인덱싱

**주의점**

- 베어 모델 ID 범퍼 인싱은 공급자 간 충돌 시 마스크 쓰기 슬라이더가 있습니다.
 - "반드시 provider/model 로마 조회"를 강제로 종료하거나, 베어 조회는 모호하게 바꾸는 편이 안전합니다.

## 6) 보안/인증/키 관리

- `app/service/auth_service.py`
 - API 키 생성/해시 저장
 - 무기명 토큰 검증
 - 관리자 마스터 키 검증

**장점**

- “키 발급/폐기/조회”의 최소 운영 단위를 서비스 계층에서 제공할 수 있는 구조입니다.

## 7) RateLimit미들웨어

- `app/middleware/rate_limit.py`
 - in-memory 괜찮아요
  - `/v1*`만 제한
 - 현재 구현은 클라이언트 IP 기반입니다.

**평가**

- 단독 제외/개발 환경에는 충분하지만, 다중 제외(수평 확장)에서는 Redis 등 외부 리소스 기반으로 교체하는 게 일반적입니다.

## 8) 종합 평가

- 설계 성숙도: 높음
 - 공급자 레지스트리 + 모델 레지스트리 + 인증 + 속도 제한 + 확장 구조
- 운영 적합성: 중상
 - rate 한도의 우려스러운 입장, 모델 id는 개선될 여지가 있습니다.
- 유지보수성: 중상
 - 레이어가 괜찮다고 생각하며, 별 모듈(controllers/service/repository/middleware)이 분리됨

## 9) 고도화 권장 사항

1. 속도 제한 키를 API 키 기반으로 전환(또는 IP+API 키 혼합)
2. 모델 ID를 교체해야 합니다(provider/model만 해당).
3. 모델 레지스트리 새로 고침 실패 시 backoff/retry 계속 상태(/admin)
