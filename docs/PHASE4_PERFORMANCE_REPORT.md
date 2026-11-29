# 평가회차 종합점수 성능 실험 보고서

## 목적과 현재 상태

Phase 3에서 검증한 평가번호 평균, 유형 평균, 가중치 재분배, 자기평가·NULL 처리 및 정렬을 유지하면서 Oracle 조회 경로를 비교한다. 세 단계가 반환하는 값과 순서가 같을 때 실행시간 및 읽기 비용을 비교한다. [Phase 3 정책](PHASE3_EVALUATION_SPEC.md) · [기준선 SQL](../backend/app/evaluations/sql/round_scores_baseline.sql)

| 상태 | 범위 |
| --- | --- |
| **IMPLEMENTED** | 전용 스키마 설치·합성 확대 SQL, A/B/C 측정 및 검증 CLI, 보고서 게시, React 비교 화면 |
| **VERIFIED** | 성능 테스트 37개(실제 Oracle 기준선 조회 1개 포함), FastAPI 회귀 96개(시연 Oracle 읽기 포함). |
| **VERIFIED** | `DBPROJECT_PERF`의 1001회차 기준선 조회와 15개 출력 컬럼을 Oracle에서 확인했다. 직원 170명, 평가 12,800건, 항목 25,600건인 실험 데이터에서 680행이 반환됐다. |
| **BLOCKED** | 전용 계정에 실제 커서 조회 권한이 없어 A/B/C 비교, 인덱스 및 MV 생성·갱신 비용 측정은 대기 중이다. |

| 단계 | 실제 반복 중앙값 | 실제 Buffers / Reads | 실제 실행계획 | Oracle 동일성 |
| --- | --- | --- | --- | --- |
| A · Baseline | 부분 보고서 · 비교 미완료 | 미측정 | 권한 오류 | 680행·15컬럼, 반복 결과 확인 |
| B · Index | 미측정 | 미측정 | 미수집 | 기준선 권한 해결 대기 |
| C · Materialized View | 미측정 | 미측정 | 미수집 | 기준선 권한 해결 대기 |

초기 부분 보고서의 마지막 표본은 `ORA-00942`, SQL ID·child·계획은 NULL, 접근 목록은 빈 배열이었다. 실제 시연에서 쓰는 계정과 독립적인 성능 계정으로 `SYS.V_$SESSION`, `SYS.V_$SQL`, `SYS.V_$SQL_PLAN`, `SYS.V_$SQL_PLAN_STATISTICS_ALL`을 직접 조회했으며 모두 `ORA-00942`였다. 또한 `DBMS_XPLAN.DISPLAY_CURSOR`는 `V$SQL` 조회 권한 부재를 반환했다. 성능 스키마에 실험 후보 인덱스 및 MV는 존재하지 않았다. [기존 계정 권한 부여 절차](../performance/README.md)

보호 대상의 읽기 전용 점검에서 `DBPROJECT`와 `DBPROJECT_DEMO`는 각각 테이블 27개, 활성 트리거 22개, 평가 512건, 항목 1,024건이었으며 새 실험 인덱스·MV는 없었다. 기존 구축 SQL 8개와 Phase 3 기준선 파일도 Git 기준과 일치했다.

## 방법과 비교군

| 단계 | 비교 대상 | 검토할 실행 경로 |
| --- | --- | --- |
| A | Phase 3 쿼리의 스키마 한정자만 실험 소유자로 바꿔 실행한다. | 실제 `프로젝트평가` 접근과 회차 필터, `평가항목결과`의 평가번호 조인. |
| B | A의 실제 접근 경로와 기존 인덱스를 확인한 뒤 `프로젝트평가(회차번호, 피평가자직원번호)` 후보를 적용하고 A와 **같은 SQL·바인드**로 실행한다. | 좁은 회차 또는 직원 조건에서 후보가 사용되는지, 전체 회차 조회에서 전체 스캔이 선택되는지 관찰한다. |
| C | B의 설정에서 평가번호 단위 AVG와 항목 COUNT를 저장한 MV를 `evaluation_scores` CTE에서 명시적으로 읽는다. | 실제 계획의 `PERF_EVALUATION_AVG_MV` 접근을 확인한다. 유형 평균 이후 SQL은 그대로 사용한다. |

`평가항목결과(평가번호, 평가항목번호)`와 `평가유형가중치(회차번호, 평가유형)`는 기존 PK의 선두 컬럼을 활용할 수 있다. CLI는 설치된 인덱스의 컬럼 순서·유효성·가시성을 기록하고, 회차번호 선두 인덱스가 이미 유효하면 중복 검토를 위해 후보 생성을 중단한다. 실행계획에서 후보 미사용이나 성능 저하가 관찰돼도 실제 결과를 기록한다.

### 수집 및 결과 동일성 기준

- 회차·직원 바인드, Oracle과 드라이버 버전, 실행 환경, 데이터 건수·통계 수집일·stale 표시, 기준선 파일 해시를 기록한다. 동일 커서 설정에서 각 단계의 최초 1회와 이후 10회 이상을 별도로 수집한다.
- 경과시간은 `execute` 시작부터 전체 행 fetch까지의 클라이언트 실측이다. 최초 실행은 그 단계 첫 실행이며 캐시 플러시나 데이터베이스 재기동은 하지 않는다. 반복 중앙값에는 최초 실행이 포함되지 않는다.
- 실험 세션에서 `STATISTICS_LEVEL=ALL`을 사용한다. 실험별 태그·전체 SQL 텍스트와 child별 실행·전체 fetch 증가분을 대조해 이번 실행을 특정한 뒤 `DBMS_XPLAN.DISPLAY_CURSOR(..., 'ALLSTATS LAST ...')`의 SQL ID·child·Plan Hash를 확인한다. Buffers는 루트 연산의 일관·현재 모드 읽기 합, Reads는 물리적 블록 읽기, Rows는 실제 fetch 행 수와 가능한 경우 루트 `LAST_OUTPUT_ROWS`를 기록한다. 수집 불가 값은 NULL이며 중앙값에 사용된 유효 표본 수를 별도로 기록한다. [Oracle 실행계획 통계](https://docs.oracle.com/en/database/oracle/oracle-database/26/arpls/DBMS_XPLAN.html) · [Oracle LAST 통계 컬럼](https://docs.oracle.com/en/database/oracle/oracle-database/26/refrn/V-SQL_PLAN_STATISTICS_ALL.html)
- 결과 집합은 모든 컬럼의 다중집합을 양방향으로 대조한다. 이는 양방향 MINUS의 차이 검사에 행의 중복 수를 추가한 방식이며, A의 출력 전부를 메모리에 유지해 B DDL 이전의 값과 비교할 수 있다. 세 시점의 차이를 각각 기록하고 키 유일성과 순서 일치는 별도로 판정한다. 점수는 Decimal로 받아 원점수와 반올림 값까지 동등해야 한다. 보고서 파일에는 개별 직원 결과값을 저장하지 않는다.

### 비용과 성능 차이에 대한 가설

후보 인덱스는 회차나 직원 선택도가 높을 때 테이블 접근을 줄일 수 있다. 회차의 데이터 비중이 크면 테이블 전체 스캔보다 무작위 접근이 비싸질 수 있고, 인덱스는 추가 저장공간과 변경 비용이 든다. A/B의 접근 경로 및 Buffers·Reads 패턴으로 설명을 검증할 예정이다.

MV는 항목·평가번호 조인과 첫 집계를 사전 계산해 반복 읽기 비용을 줄일 수 있다. 유형별 집계와 가중치 적용은 조회 시 실행한다. `BUILD IMMEDIATE` 생성 시간, 추가 MV 통계 수집 시간, 할당 공간과 `REFRESH COMPLETE ON DEMAND` 갱신 시간을 따로 기록한다. 갱신 주기는 실험 배치 직후의 수동 실행이며, 원자료 변경과 갱신 사이에는 이전 값이 남는다. 검증은 실험 스키마의 미확정 항목 한 건을 바꿔 갱신 뒤 값을 대조하고, 원값 복원 후 전체 갱신까지 확인한다. 실제 Oracle Free 권한과 지원 여부, 효과와 한계는 설치 환경에서 세 단계를 실행한 결과로 판정한다. [Oracle MV 생성·갱신](https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/CREATE-MATERIALIZED-VIEW.html)

## 재현 및 게시

- 계정 생성, 01 → 02 → 선택적 합성 확대 → 03, 무결성·통계 수집, 규모별 데이터 수, CLI와 스냅샷 복구 절차를 제공한다. [성능 실험 사용법](../performance/README.md)
- 검증된 요약만 정적 결과 파일로 게시한다. 실험 실행 API는 제공하지 않는다. 결과 파일이 없을 때 React는 **아직 실험 결과가 없습니다**를 표시한다.
