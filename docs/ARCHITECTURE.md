# 시스템 아키텍처

```mermaid
flowchart LR
    UI["React · TypeScript · Vite"]
    API["FastAPI · /api"]
    DEMO["Oracle Free 26ai · DBPROJECT_DEMO"]
    HEALTH["Oracle 기본 진단 연결"]
    CLI["격리 성능 스키마 · Python CLI"]
    FILES["검증된 게시용 JSON · 실행계획 TXT"]
    UI -->|업무 API · Bearer 토큰| API
    API -->|Thin · 바인드 SQL · PL/SQL| DEMO
    API -->|SELECT 1 FROM DUAL| HEALTH
    CLI -->|검증 후 게시| FILES
    UI -->|정적 파일 조회| FILES
```

[라우팅](../frontend/src/App.tsx) · [FastAPI 진입점](../backend/app/main.py) · [기본 연결](../backend/app/database.py) · [시연 연결](../backend/app/staffing/session.py) · [스키마 역할](DATABASE.md#스키마별-역할)

## 인증 및 권한

- API는 시연용 로컬 Bearer 토큰 두 개를 사용한다. 서버가 토큰을 PM 또는 경영관리직원 번호에 매핑하고 매 요청에 재직·서브타입을 확인한다. PM은 본인 요청만 열람하며 진행 프로젝트의 현재 담당 PM 자격을 등록 시 다시 확인한다.
- 토큰은 역할마다 다르고 허용 문자(영문, 숫자, 밑줄, 하이픈)로 32~256자다. React 메모리에만 보관하며 로그아웃·새로고침 때 초기화된다. 실서비스 인증 만료·폐기·감사는 향후 구현 범위다.
- 시연 업무 연결은 `SESSION_USER`와 `CURRENT_SCHEMA`가 모두 `DBPROJECT_DEMO`이며 프록시 사용자가 없어야 한다. 쓰기에는 별도로 `DEMO_ALLOW_WRITES=true`가 필요하다. 응답에 Oracle 오류 원문과 접속 정보는 포함하지 않는다. [인증 구현](../backend/app/staffing/auth.py) · [React 세션](../frontend/src/demo/DemoSession.tsx)

## 충원 요청과 자동 완료

| API | 권한과 데이터 |
| --- | --- |
| `GET /api/staffing/session`, `GET /api/demo/readiness` | 두 역할 인증과 준비 상태 |
| `GET /api/projects/active`, `GET /api/staffing/jobs` | 진행 프로젝트와 직무. PM 프로젝트는 담당 범위로 제한 |
| `GET /api/staffing-requests`, `GET /api/staffing-requests/{request_id}` | 상태 필터, 승인 및 실제 배정 조회 |
| `POST /api/staffing-requests` | PM의 요청 생성. 같은 PM의 프로젝트·직무·기간·인원·비율·정규화한 사유가 같은 재전송은 기존 결과 반환 |
| `POST /api/staffing-requests/{request_id}/approve` | 경영관리직원. `DBP_BR.approve_request`로 승인 인원·20/50/100% 비율·처리 정보를 반영 |
| `GET /api/staffing-requests/{request_id}/candidates` | 경영관리직원. 충원 중인 요청의 승인 기간 전체 기준 추천 |
| `POST /api/staffing-requests/{request_id}/assign` | 경영관리직원. 선택 기간의 후보·잔여율·중복을 다시 확인한 뒤 투입을 저장 |

추천은 재직 중이고 필수기술·최소등급과 가용 투입률을 충족하는 후보만 남긴다. Python은 우대 충족 개수, 관련 숙련도 합(상 3·중 2·하 1), 경험개월수 합, 최소 잔여율 순으로 내림차순 정렬하고 직원번호로 동점을 해소한다. 가용량은 **기간 전체의 최대 동시 투입률**을 100에서 뺀 값이다. 양 끝을 포함하고 같은 시각에는 시작을 종료보다 먼저 센다. 요청·기술 SQL은 후보 근거 조회에 쓰인다. [추천 알고리즘](../backend/app/staffing/recommendation.py) · [충원 SQL](../backend/app/staffing/repository.py)

쓰기는 프로젝트 → 직원(직원번호 순) → 요청 순으로 잠근다. 배정은 요청의 프로젝트·직무·승인투입률을 쓰며, 기간은 승인 요청 안에 있어야 한다. `DBP_TR_ASSIGN` 문장 단계가 `DBP_BR.auto_complete_requests`를 호출해 승인 인원 충족 시 자동 완료하며 승인자·처리시각을 보존한다. API는 처리 후 같은 트랜잭션에서 결과를 읽고 성공 시 커밋하고 오류 시 롤백한다. 반려 상태는 조회할 수 있다. [서비스](../backend/app/staffing/service.py) · [DBP_BR과 트리거](../database/schema/03_DDL_업무규칙_구현.sql)

일반 오류는 인증 401, 권한 403, 대상 없음 404, 중복·동시성·상태 충돌 409, 입력 검증 422, 연결·DB 작업 오류 503으로 구분한다. API의 기배정 확인과 `DBPROJECT`·`DBPROJECT_DEMO`의 함수 기반 고유 인덱스가 요청별 중복을 차단한다. [중복 배정 검증](VALIDATION.md#동일-요청의-중복-배정)

## 회차별 종합점수

경영관리직원이 조회하며 확정·미확정 회차를 모두 제공한다. 조회 명단은 전체 직원이고 `demo_cursor(write=False)`로 바인드 SELECT를 실행한다. 점수 응답은 `Cache-Control: no-store`를 사용한다. [평가 API](../backend/app/evaluations/router.py) · [기준선 SQL](../backend/app/evaluations/sql/round_scores_baseline.sql)

### 집계 단위와 산식

1. 평가번호별 항목 산술평균을 계산한 뒤 직원·회차·유형별로 평가번호 평균을 다시 산술평균한다. 평가 1건의 비중은 동일하다. 항목이 없는 등록 평가는 건수에 남고 점수 평균에서 제외된다.
2. 예를 들어 2026년 시드의 PM 40·고객 30·동료 20·자기 10은 회차별 저장값이다. 점수가 있는 외부 평가(PM·고객·동료)가 하나 이상이면 평균과 가중치가 있는 유형을 산입한다. 외부 유형의 저장 가중치가 0이어도 외부 점수 존재 조건은 충족한다.
3. 종합점수는 **Σ(유형 평균 × 적용 가중치) / NULLIF(Σ 적용 가중치, 0)**이다. 누락 유형은 분자와 분모에서 빠지며 고객만 누락되면 유효 가중치는 70이다. 미평가, 항목 없음, 자기평가만 존재, 가중치 합 0은 각각 `no_evaluation`, `no_items`, `self_only`, `zero_weight`로 구분하고 종합점수를 NULL로 반환한다.
4. Oracle NUMBER로 집계하고 API는 Decimal을 십진 문자열로 반환한다. 원점수로 정렬하고 동점은 직원번호 오름차순이다. 표시 점수에만 `ROUND(score, 2)`를 적용한다.

| GET 경로 | 응답 |
| --- | --- |
| `/api/evaluations/rounds` | 회차 목록과 확정 여부 |
| `/api/evaluations/rounds/{round_id}/weights` | 네 유형 저장 가중치 |
| `/api/evaluations/rounds/{round_id}/scores` | 직원별 점수, 유형별 건수·평균·가중치, 유효 가중치와 산정상태 |
| `/api/evaluations/rounds/{round_id}/scores/{employee_id}` | 미수신 유형, 산식과 산정불가 사유 |

## 특정 시점 투입 이력과 성능 화면

`GET /api/assignments`는 경영관리직원이 필수 기준일과 선택 프로젝트명으로 조회한다. 투입시작일·종료일 양 끝을 포함하고 열린 종료일도 처리한다. 프로젝트·직원·직무·투입기간·비율을 반환한다. [투입 라우터](../backend/app/assignments/router.py) · [조회 SQL](../backend/app/assignments/repository.py)

성능 화면의 두 정적 JSON은 측정 데이터의 공개 요약이다. 운영 평가 API는 기준선 SQL로 조회한다. MV는 격리 실험에서 명시적으로 사용하며 SQL 재작성도 별도 실험 환경에서 비교했다. [성능 페이지](../frontend/src/performance/PerformancePage.tsx) · [실험 증빙](../performance/README.md)
