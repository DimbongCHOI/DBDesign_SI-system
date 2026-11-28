# 평가회차별 종합점수 조회

## 조회 범위와 권한

경영관리직원은 회차별 직원 종합점수와 유형별 계산 근거를 조회한다. PM 토큰은 평가 엔드포인트에서 403, 인증이 없거나 유효하지 않으면 401을 반환한다. 시연 토큰을 기존 방식으로 인증하고 `DBPROJECT_DEMO`의 `직원.재직상태`와 `경영관리직원` 서브타입을 확인한다. 세션 사용자·현재 스키마·프록시 검사에는 기존 시연 연결을 사용한다. [Phase 2 인증·연결 방식](PHASE2_API_SPEC.md)

회차 확정 상태는 `평가회차.확정여부`에서 읽는다. 확정 `Y`와 미확정 `N` 모두 조회할 수 있으며 React는 미확정 회차의 검색 영역과 상세에 **미확정 · 참고용 점수**를 표시한다. 결과 명단은 해당 조회 시점의 전체 `직원`이다. 평가를 받은 개발자와 미평가 직원의 구분은 실제 회차 데이터로 결정한다.

평가 조회 트랜잭션은 `demo_cursor(write=False)`에서 바인드 SELECT만 실행하고 세션과 커서를 닫는다. `DEMO_ALLOW_WRITES`의 값은 평가 조회에 영향을 주지 않는다. 응답에는 업무에 필요한 이름·직원번호와 요약 점수만 포함하고 `Cache-Control: no-store`를 설정한다. 개인 식별용 민감 컬럼, 연락처, 자격증명, 평가 자유서술과 Oracle 오류 원문은 응답에서 제외한다.

## 집계 단위와 산식

1. 선택한 회차의 `프로젝트평가`를 `평가항목결과.평가번호`와 연결한다. 한 평가번호에서 평점의 산술평균을 계산하고 항목 수를 기록한다. 항목에 별도 가중치는 없다. 항목 결과가 아직 없는 평가도 등록 건수에 포함하되 점수가 없는 평균은 NULL이다.
2. 직원·회차·평가유형별로 평가번호 평균을 산술평균한다. 평가 1건당 같은 비중이며, 여러 프로젝트에 걸친 평가에도 같은 규칙을 적용한다. 평균이 NULL인 평가번호는 유형 평균에서 제외한다.
3. `평가유형가중치`에서 `(회차번호, 평가유형)`에 일치하는 실제 저장값을 사용한다. 2026년 기존 시드의 40·30·20·10은 저장 데이터이며 SQL 상수가 아니다.
4. 평균이 있는 외부 유형(PM·고객·동료)이 하나 이상일 때 평균과 가중치가 있는 유형을 산입한다. 자기평가도 이 조건에서 산입한다. 객관적 근거를 확보하기 위한 시연 웹 정책이다. 가중치 0인 외부 평가라도 점수가 있으면 외부 평가 존재 조건을 충족하고 그 유형 자체의 종합점수 기여는 0이다.
5. 종합점수는 **Σ(유형 평균 × 적용 가중치) ÷ NULLIF(Σ 적용 가중치, 0)**이다. 유형이 누락되면 분자와 분모에서 함께 빠지므로 남은 가중치에 비례해 재분배된다. 고객만 누락된 시드 가중치 사례에서는 분모가 70이다.

| 상황 | API 상태와 화면 |
| --- | --- |
| 유형 미수신 | 해당 유형 평균·적용 가중치 NULL. 화면에서 `—`. 등록 평가가 0건이면 상세의 미수신 목록에도 포함 |
| 평가 기록은 있지만 평점이 없는 유형 | 유형 점수 NULL, 평가건수와 평점 있는 평가건수를 별도 반환 |
| 모든 유형 미평가 | `no_evaluation`, 종합점수 NULL, 화면에 **미평가** |
| 등록 평가가 있으나 항목 평점이 전부 없음 | `no_items`, 종합점수 NULL |
| 점수가 있는 유형이 자기평가뿐 | `self_only`, 종합점수 NULL, 화면에 **산정불가** 및 사유 |
| 산입 가능한 가중치 합계 0 | `zero_weight`, 종합점수 NULL. 저장된 가중치 0과 미설정 NULL을 구분 |

Oracle NUMBER로 유형 평균·가중합·종합점수를 계산한다. Python은 평가 원자료를 집계하지 않고 SQL 결과를 묶어 응답한다. 점수 NUMBER는 평가 커서의 출력 핸들러로 Decimal로 읽고 API에서 십진수 문자열로 보낸다. 원점수는 정렬에 사용하고 동점이면 직원번호 오름차순이다. 표시용 종합점수만 `ROUND(score, 2)`로 계산하며, 예를 들어 4.165는 4.17점이다. 가상 예제 PM 4.5·고객 4.0·동료 4.0·자기 4.5에 40·30·20·10을 적용하면 4.25점이다. [python-oracledb NUMBER 정밀도](https://python-oracledb.readthedocs.io/en/v3.0.0/user_guide/sql_execution.html#fetched-number-precision)

## API 명세

| GET 경로 | 응답 |
| --- | --- |
| `/api/evaluations/rounds` | `round_id`, `year`, `half`, `confirmed` 목록 |
| `/api/evaluations/rounds/{round_id}/weights` | `round`와 PM·고객·동료·자기 가중치 목록. 미설정은 NULL |
| `/api/evaluations/rounds/{round_id}/scores` | `round`와 정렬된 `scores`. 직원이 없으면 빈 목록 |
| `/api/evaluations/rounds/{round_id}/scores/{employee_id}` | `round`, `employee`, 미수신 유형 `missing_types`, `formula`, 산정 불가 사유 `reason` |

각 직원 결과에는 `employee_id`, `employee_name`, `type_scores`, `effective_weight`, `weighted_sum`, `score`, `display_score`, `score_status`가 있다. 유형별로 평균, 전체 평가건수, 평점 있는 평가건수, 항목 수와 저장·적용 가중치를 반환한다. 존재하지 않는 회차·직원은 404, 형식이 잘못된 경로값은 422, 시연 접속이나 조회 실패는 503이다.

## Phase 4에서 사용할 기준선 SQL

[round_scores_baseline.sql](../backend/app/evaluations/sql/round_scores_baseline.sql)은 API가 직접 실행하는 읽기 전용 기준선이다. `:round_id`는 회차번호 NUMBER, `:employee_id`는 직원번호 VARCHAR2로 전체 명단 조회 시 NULL을 바인딩한다. 출력은 직원당 PM·고객·동료·자기 4행이고 각 행에는 평균·건수·가중치와 그 직원의 종합점수가 있다. 종합점수와 직원번호로 정렬한 뒤 유형 순서를 적용한다.

평가번호 집계 후에 유형별 집계를 수행하고, 직원 명단과 4개 고정 유형의 조합에 가중치 PK 및 유형 집계를 조인한다. 기존 평가 서브타입과 평가항목 정의·프로젝트·개발자 FK는 데이터 무결성의 근거다. 점수 쿼리는 부모의 평가유형을 사용하고 이들 테이블을 다시 조인해 행을 늘리지 않는다. 실제 Oracle 검증에서는 네 서브타입의 부모 연결을 `EXISTS`로 대조하고 평가·항목 원건수를 별도로 센다. [구축 스키마와 규칙](SCHEMA_ANALYSIS.md)

Phase 4 비교는 같은 데이터와 바인드로 시작한다. 결과 키 `(round_id, employee_id, evaluation_type)`의 유일성과 행 수, 양방향 `MINUS`로 전체 점수·가중치·건수·NULL·산정 상태를 대조한다. 정렬 순서도 대조한 뒤 실제 실행계획과 측정치를 비교한다. 인덱스와 MV 실험은 별도 성능 스키마에서 진행한다. [성능 실험 계획](IMPLEMENTATION_PLAN.md)

## 검증 및 재실행

PowerShell의 `backend`에서 백엔드 테스트를 실행한다. 시연 접속과 경영관리직원 토큰 설정 후 실제 Oracle 읽기 전용 테스트를 활성화할 수 있다.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
$env:RUN_ORACLE_EVALUATION_TESTS = '1'
.\.venv\Scripts\python.exe -m pytest -q -s -p no:cacheprovider
Remove-Item Env:RUN_ORACLE_EVALUATION_TESTS
```

프런트엔드 빌드는 `frontend`에서 `npm.cmd run build`로 확인한다. [시연 계정 설정](DEMO_DATABASE_SETUP.md)

- **IMPLEMENTED** · 관리자 전용 4개 GET API, 평가 React 화면, Oracle 기준선 SQL.
- **VERIFIED** · 구축 시드의 시연 Oracle 상·하반기 각각 100명(산정 70명), 평가 256건, 항목 512건. 총 512개 평가 및 1,024개 항목이 원건수와 일치했고 두 회차 전 직원의 유형 평균·종합점수를 독립 유리수 계산으로 대조했다. 두 회차 모두 미확정이다.
- **VERIFIED** · 백엔드 73개 테스트 및 Vite 빌드가 통과했다. Chrome에서 실제 FastAPI를 통해 PM 권한 거부, 관리자 로그인, 두 회차 조회, 상세·미평가 표시와 320px 화면을 확인했다.
- **PLANNED** · 격리 성능 스키마의 인덱스·Materialized View 비교.
