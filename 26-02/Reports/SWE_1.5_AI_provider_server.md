# [SWE_1.5] AI Provider Server — 코드 검토 및 분석

## 1) 프로젝트 개요

- 목적: OpenAI 호환 API + Provider/Model 관리 API + MCP을 포함하는 “운영 공간” AI Provider Server
- 특징(의존성/코드 기준):
 - SQLAlchemy + Alembic + asyncpg(Postgres)
 - Redis 캐시(비동기)
 - 공급자 어댑터(HTTPX + tenacity 재시도)
 - Metrics(Prometheus), 보안(JWT/Jose, passlib)에 의존합니다.

## 2) 기술 스택/런타임

- Python `>=3.11`
- FastAPI, 유비콘
- 저장:
 - Postgres(Async SQLAlchemy)
 - Redis 캐시
- 관측 가능성:
 - `prometheus-client`
 - `structlog`

## 3) 엔트리포인트 상태(중요 이슈)

- `pyproject.toml`은 `ai-provider-server = "main:run_server"`을(를) 독서로 선언
- 현재 코드베이스(최상위 2-depth) 기준으로 `main.py`/`create_app`/`run_server` 연결이 확인되지 않음
 - `controllers/openai.py`, `controllers/provider.py`은 존재합니다
 - `services/provider.py`, `repositories/provider.py`, `config/settings.py` 등 핵심 레이어는 존재합니다

### 평가

- 현재 상태는 “핵심 층은 큰 규모로 존재”하지만, 실제 앱 조립(Composition root)이 연결/분리되어 있어
  - 실행 가능성/배포 가능성이 불명확
  - 구조적으로는 아키텍처 설계가 진행 중인 단계로 보임

## 4) 아키텍처 레이어링(코드 근거)

- `config/settings.py`: 광범위한 작동 설정(DB/Redis/Security/Logging/Metrics/Cache/Provider/Model/Extensions)
- `domains/provider.py`: Provider/Model/Topology/Registry 녹(dataclass)
- `adapters/provider_adapters.py`: Provider별 통신/헬스체크/모델 가져오기 어댑터
- `services/provider.py`: Provider/Model 관리합니다
- `repositories/provider.py`: DB 영속화 + 쿠키
- `controllers/*`: OpenAI 호환 API 및 공급자 관리 API 라우터
- `extensions/mcp/*`: MCP 서버 관리자

## 5) 저장소 설계(주요셉)

- `repositories/provider.py`
 - Repository 위치와 SQLAlchemy ORM 모델(Base/Provider/Model)이 동일 위치 팽창
  - 캐시 계층과 DB 계층이 같이 섞여 있음

### 평가

- 장점: 단일 파일에서 DB schema/Repository를 함께 볼 수 있어 초기 개발 속도가 빠름
- 단점: 레이어 결합도가 높아져 유지보수/테스트 난이도가 상승
 - 참고: ORM 모델 정의를 `models/`로 분리하고 저장소는 쿼리/트랜잭션에 집중되어 있습니다.

## 6) 어댑터 설계(운영 시점)

- `adapters/provider_adapters.py`
 - `BaseProviderAdapter`가
    - 공통 HTTP 클라이언트 구성
    - auth header 구성(api_key/basic)
    - tenacity 기반 retry `_make_request()` 제공
 - `OpenAIAdapter`는 `/models`로 모델을 가져오고 휴리스틱 기반 기능이 있습니다.

### 평가

- 운영에서 중요한 “timeout/limits/retry/health_check”가 어댑터 레벨에 존재하는 것은 좋은 방향입니다
- 중력 능력 억이 휴리스틱(모델 id 문자열 기반)에 의존해 끌어당길 수 있음

## 7) 캐시 설계

- `utils/cache.py`
 - Redis 백엔드 + 메모리 대체 구조
 - 기본적으로 직렬화는 pickle 우선, 실패 시 JSON fallback

### 평가

- 다기능 캐시 유틸로서 실용적
- 피클 사용은
  - 언어/버전/보안(신뢰되지 않은 데이터 역직렬화) 이슈가 있어
 - 운영에서는 JSON 직렬화/명시를 선호하는 경우가 많습니다

## 8) 서비스 측면(ProviderService)

- `services/provider.py`
 - 제공자 CRUD + 모델 동기화(원격 모델 목록과 장소를 맞춤)
 - 제거 대신 더 이상 사용되지 않음
 - 메트릭 카운터 증가 등 운영 기능이 포함되어 있습니다.

### 평가

- 기능 범위가 가장 넓고, 운영에 필요한 고려(동기화/메트릭/캐시)가 포함되어 “목표”는 매우 명확함
- 실제로 이 모든 기능을 갖고 있는 FastAPI app 조립부가 아닌 현재는 설계/구현이 분리된 상태

## 9) 종합 평가

- 설계/아키텍처 성숙도(의도): 매우 높음
 - DB/Cache/Metrics/Security/Adapter/Sync/MCP 등의 운영요소를 포함하게 합니다.
- 현재 코드 완성도/실행 가능성: 중하
 - 앱 진입점 부재/불일치
 - 저장소 파일의 레이어 혼재

## 10) 고도화 권장 사항(우선순위)

1. `main.py`(또는 `app/main.py`)을 추가하여 FastAPI app 조립(lifespan/routers/dependencies/middleware)
2. ORM 모델 분리 + 저장소 권한 축소
3. 능력 제한/모델링은 models.dev 등 "권위 있는 소스"와 결합하도록 구성합니다.
4. pickle 기반 논리화를 재검토(JSON 기반)
