# 평가회차 Oracle 성능 실험

평가회차 종합점수의 기존 Baseline/Index/MV 세 실험과 직원 상세 SQL 재작성 A~F 실험을 보존한다. 기존 실험은 `DBPROJECT_PERF` 또는 `DBPROJECT_PERF_LARGE`, 재작성 실험은 `DBPROJECT_PERF_REWRITE`에서 실행했다. 게시 파일을 조회하는 React 화면은 업무 API 연결 없이 사용할 수 있다. [기준선 산식](../docs/ARCHITECTURE.md#집계-단위와-산식) · [스키마 역할](../docs/DATABASE.md#스키마별-역할)

## 실측 결과

### Baseline, Index, Materialized View

회차 1001은 2027년 상반기다. 세 단계가 실제 반환한 값·중복·정렬·키 유일성, 반복 안정성, MV 변경 감지·전체 갱신·원복을 검증했다.

| 실험 | 직원 / 평가 / 항목 | 반환 행 | 중앙값(ms) Baseline / Index / MV | Buffers Baseline / Index / MV | 자료 |
| --- | --- | ---: | --- | --- | --- |
| 중규모 전체 직원 | 170 / 12,800 / 25,600 | 680 | 13.827 / 11.912 / 4.145 | 296 / 296 / 82 | [JSON](results/medium.json) · [Baseline](results/medium_baseline_plan.txt) · [Index](results/medium_index_plan.txt) · [MV](results/medium_mv_plan.txt) |
| 대규모 전체 직원 | 500 / 100,864 / 201,728 | 2,000 | 87.550 / 91.422 / 18.803 | 1,793 / 1,793 / 538 | [JSON](results/large_all.json) · [Baseline](results/large_all_baseline_plan.txt) · [Index](results/large_all_index_plan.txt) · [MV](results/large_all_mv_plan.txt) |
| 대규모 직원 1명 | 500 / 100,864 / 201,728 | 4 | 28.920 / 28.237 / 7.056 | 738 / 738 / 526 | [JSON](results/large_employee.json) · [Baseline](results/large_employee_baseline_plan.txt) · [Index](results/large_employee_index_plan.txt) · [MV](results/large_employee_mv_plan.txt) |

후보 인덱스는 세 실험 모두 실행계획에 사용되지 않았다. 명시적으로 조회한 MV는 2차 유형 평균과 가중치 계산은 유지하고 평가번호별 평균·항목 수 집계를 사전 계산한다. 중규모 MV는 589,824바이트를 할당했고, 생성 110.940ms, 통계 수집 75.348ms, 전체 갱신 321.786ms, 원복 후 전체 갱신 114.807ms가 측정됐다. 대규모 두 측정의 MV는 각각 5,242,880바이트를 할당했다. 데이터 건수 동일은 내용 전체의 검증과 구분하며, 해시 기록은 원본의 검증 범위를 따른다. [대규모 무결성](results/large_integrity.json)

### 대규모 SQL 재작성 및 후보 복합 인덱스

1001회차 `E2027001`을 같은 데이터·통계로 비교했다. 각 단계의 최초 1회, 반복 10회, Buffers·Reads, 실제 커서 실행계획을 수집했다. 대규모 참조 스키마와 채점 입력 5종의 지문을 대조했다.

| 단계 | 조건 | 최초(ms) | 중앙값(ms) | Buffers | 후보 인덱스 실제 사용 | 실행계획 |
| --- | --- | ---: | ---: | ---: | --- | --- |
| A | 기존 SQL | 47.859 | 26.117 | 765 | 미설치 | [TXT](results/index_rewrite_original_baseline_plan.txt) |
| B | 기존 SQL + Index | 73.232 | 28.348 | 765 | 미사용 | [TXT](results/index_rewrite_original_index_plan.txt) |
| C | 개선 SQL | 13.684 | 3.716 | 759 | 미설치 | [TXT](results/index_rewrite_optimized_baseline_plan.txt) |
| D | 개선 SQL + Index | 10.090 | 1.115 | 43 | 사용 | [TXT](results/index_rewrite_optimized_index_plan.txt) |
| E | 선택적 OR 제거 | 41.579 | 26.610 | 765 | 미설치 | [TXT](results/index_rewrite_or_only_baseline_plan.txt) |
| F | 선택적 OR 제거 + Index | 18.264 | 1.411 | 49 | 사용 | [TXT](results/index_rewrite_or_only_index_plan.txt) |

기존 SQL B는 인덱스를 설치해도 `프로젝트평가`를 전체 스캔했다. A→C는 직원 전용 조건, 평가 원천의 조기 필터 등 재작성 효과를 보여준다. C→D에서는 힌트 없이 `PERF_EVAL_ROUND_EMP_IX`의 `INDEX RANGE SCAN`과 ROWID 접근이 실행됐다. E→F에서 `TEMP TABLE TRANSFORMATION`이 남아도 인덱스를 사용하므로 CTE 구체화만으로 기존 미사용을 설명할 수 없다. A→D는 중앙값 **95.7%**, Buffers **94.4%** 감소했다. 모든 단계의 읽기 중앙값은 0, 반환 행은 4였다.

A~F의 **15개 컬럼, 중복, 행 키와 정렬**이 일치했고 양방향 차집합은 모두 0건이다. 별도로 직원 500명·2,000행과 누락 평가·자기평가만 존재·평가항목 없음·미평가·가중치 0 사례를 대조했다. 두 종류의 실험은 별도 조건에서 측정했으므로 MV와 재작성 간 직접 우열은 판정하지 않는다. [측정 JSON](results/index_rewrite.json) · [동일성 JSON](results/index_rewrite_integrity.json)

## 1. DBA가 승인한 PDB에 실험 스키마 준비

1. DBA는 시연·운영과 구분된 실험 범위를 준비한다. [01_admin_setup.sql](sql/01_admin_setup.sql)을 승인한 **PDB의 관리자 연결**에서 SQLcl 또는 SQL*Plus로 수동 실행한다. 지정한 PDB 이름과 승인된 영구 테이블스페이스의 일반 식별자, 큰따옴표·공백·앰퍼샌드가 없는 새 임의 비밀번호를 입력한다. 비밀번호를 스크립트·spool·공유 명령줄에 기록하지 않는다. 500 MB 쿼터는 출발점이며 규모와 DBA 정책에 맞춰 검토한다.
2. `DBPROJECT_PERF` 소유자로 새 연결을 열고 사용자·현재 스키마·PDB를 확인한다. 빈 스키마에 [기존 01 DDL](../database/schema/01_DDL_테이블_및_제약조건_생성.sql)과 [기존 02 시드](../database/seed/02_DML_테스트_데이터_삽입.sql)를 실행한다.
3. 확대 실험이면 [02_scale_seed.sql](sql/02_scale_seed.sql)을 실행한다. 같은 스키마에 다시 덧붙이지 않으며, 기준 시드·초기 채번 트리거·제약조건 조건을 확인하고 실패하면 전부 롤백한다.
4. [기존 03 업무규칙 DDL](../database/schema/03_DDL_업무규칙_구현.sql)을 적용하고 보고된 `USER_ERRORS`와 `DBP_BR.check_all` 성공을 확인한다. 03의 마지막 블록은 적용된 업무규칙의 전체 점검을 실행한다. [03_gather_stats.sql](sql/03_gather_stats.sql)로 다시 무결성을 점검하고 실험 스키마 통계를 한 번 수집한다. 모든 비교군에서 이 기준 통계를 공유한다.
5. `performance/.env.example`을 Git에서 제외되는 `performance/.env`로 복사해 실제 `PERF_ORACLE_USER=DBPROJECT_PERF`, `PERF_ORACLE_PASSWORD`, `PERF_ORACLE_DSN`을 설정한다. 이 환경변수는 셸에서도 제공할 수 있다. 실행은 세션 사용자와 현재 스키마가 모두 실험 소유자이고 프록시가 NULL일 때만 가능하다.

기존 03은 DDL이므로 자동 커밋된다. 확대 데이터를 적재한 뒤 03 업무규칙 점검에 실패하면 그 복제본은 측정에 사용하지 않고 실험 복제본만 복원한다. 07의 고정 시드 건수 점검은 확대 복제본에 그대로 적용되지 않는다. 실제 커서 통계용 직접 권한과 MV 권한의 목록은 DBA 스크립트에 있다. [Oracle DBMS_XPLAN 권한](https://docs.oracle.com/en/database/oracle/oracle-database/26/arpls/DBMS_XPLAN.html) · [Oracle MV 생성 권한](https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/CREATE-MATERIALIZED-VIEW.html)

이미 구축한 계정에서 `ORA-00942`, `ORA-01031` 또는 `User has no SELECT privilege on V$SQL`이 나오면 승인된 PDB의 DBA가 [04_cursor_stats_grants.sql](sql/04_cursor_stats_grants.sql)로 커서 조회 권한만 부여한다. 기존 계정 생성과 데이터 적재는 재실행할 필요가 없다.

## 2. 데이터 규모

아래 행 수는 스크립트의 **생성 예정 건수**다. 측정에서 조회한 실제 건수는 보고서의 `environment.shape`와 `shape_after`에 기록된다.

| 데이터 구성 | 선택 회차 | 전체 평가 / 항목 예정 건수 | 선택 회차 평가 / 항목 예정 건수 |
| --- | ---: | ---: | ---: |
| 기본 시드 | 1 | 512 / 1,024 | 256 / 512 |
| 추가 12회차 × 웨이브 2 | 1001 | 12,800 / 25,600 | 1,024 / 2,048 |
| 추가 28회차 × 웨이브 7 | 1001 | 100,864 / 201,728 | 3,584 / 7,168 |

한 웨이브는 두 개의 8일 슬롯에 2026년 완료 프로젝트 20개의 관계를 재구성한다. 70명의 합성 개발자가 로테이션하며 프로젝트·필요기술·인력계획·요청·배정·고객 의뢰·평가 서브타입과 2개 항목을 연결한다. 날짜와 번호 공간을 분리하고 합성 점수를 결정적으로 변형한다. 추가 평가 512건과 결과 1,024건은 웨이브마다 검증된다. 확대 데이터는 2027년부터 배치되며 회차당 최대 11개 웨이브가 반기 안에 들어간다.

직원번호 `DBP_EMP_NO_SEQ`의 전역 3자리 상한은 999다. 확대 적재는 새 계정군 70명에 `E2027`과 고정 순번 001~070을 명시적으로 사용하고, 02가 전진시킨 시퀀스는 소비하지 않는다. 2026년 시드의 열린 투입과 신규 인력의 배정은 겹치지 않는다. PK·FK·CHECK는 적재 중 활성 상태를 유지하고, 기존 설치 순서대로 최종 트리거를 설치해 동일한 업무규칙으로 검증한다.

### 직원 500명 대규모 복제본

DBA가 승인한 PDB에 별도 `DBPROJECT_PERF_LARGE`를 만들고, [관리자 설치](sql/01_admin_setup.sql)의 객체 생성 및 직접 조회 권한을 새 계정에만 부여한다. 새 계정으로 `01` 구축 DDL과 `02` 시드를 실행한 뒤 [500명 확대 SQL](sql/05_scale_large.sql), `03` 업무규칙, [대규모 통계 수집](sql/06_gather_large_stats.sql) 순서로 실행한다. `database/validation/04_데이터_정합성_검증.sql`의 B01~B30 집계로 무결성을 대조한다.

시드 개발자 70명의 역할을 5개 집단으로 복제하고 역할 1~50만 여섯째 집단에 추가한다. 고정 직원번호 `E2027001`~`E2027400`을 사용하고 각 웨이브의 요청자·배정자·피평가자에 같은 역할 매핑을 공유한다. 스크립트는 합성 개발자 전원의 계정, 보유기술, 투입, 1001회차 평가 연결을 확인한 뒤 커밋한다. 시드 비밀번호 해시와 같은 용도의 합성 계정 표식은 인증에 사용하지 않는다.

접속은 Git에서 제외되는 `performance/.env.large` 또는 세션 환경변수에 `PERF_LARGE_ORACLE_USER`, `PERF_LARGE_ORACLE_PASSWORD`, `PERF_LARGE_ORACLE_DSN`으로 설정한다. `PERF_LARGE_ORACLE_USER`는 `DBPROJECT_PERF_LARGE`로 지정한다.

```powershell
.\backend\.venv\Scripts\python.exe -m performance.benchmark run --schema DBPROJECT_PERF_LARGE --round-id 1001 --apply --repeats 10 --output performance/results/recheck_large_all.json
.\backend\.venv\Scripts\python.exe -m performance.benchmark cleanup --schema DBPROJECT_PERF_LARGE --apply
.\backend\.venv\Scripts\python.exe -m performance.benchmark run --schema DBPROJECT_PERF_LARGE --round-id 1001 --employee-id E2027001 --apply --repeats 10 --output performance/results/recheck_large_employee.json
```

두 측정 사이에는 `maintenance.restored`와 원복 데이터, 사전 수집 통계를 대조한다. 개별 직원의 실제 평가 유형 및 갱신 검증용 평점 존재 여부는 측정 전에 확인한다. 대규모 실행에는 새 JSON 파일명을 사용한다. 두 번째 측정의 인덱스와 MV는 설치 상태 증빙을 위해 보관할 수 있다.

## 3. 측정 및 게시

PowerShell에서 저장소 루트와 기존 백엔드 가상환경을 사용한다. 실험 기간에는 같은 스키마에서 다른 작업의 통계 수집·DML과 같은 쿼리 실행을 멈춘다. 단계별 최초 실행을 구분하지만, 동일 인스턴스와 데이터 준비의 영향을 받으므로 전체 버퍼 또는 공유 풀을 비우지 않는다.

```powershell
.\backend\.venv\Scripts\python.exe -m performance.benchmark run --round-id 1001 --baseline-only --repeats 10 --output performance/results/baseline-preview.json
.\backend\.venv\Scripts\python.exe -m performance.benchmark run --round-id 1001 --apply --repeats 10 --output performance/results/recheck_medium.json
```

- `--baseline-only`는 SQL과 통계를 조회한다. 두 모드 모두 실험 세션에서만 `STATISTICS_LEVEL=ALL`, `QUERY_REWRITE_ENABLED=FALSE`를 설정한다. 기준선의 실제 계획 확인에 실패하면 부분 보고서와 종료 코드 1을 반환하며 후보 인덱스와 MV는 생성 단계에 들어가지 않는다.
- `--apply`는 깨끗한 실험 스키마에서 A를 먼저 실행한다. A의 실제 계획과 기존 인덱스를 확인하면 [후보 인덱스](sql/index_candidate.sql)를 생성해 같은 SQL로 B를 수행한다. 이후 [MV](sql/create_evaluation_mv.sql)를 생성하고 해당 객체를 명시적으로 조회해 C를 실행한다. C에는 B의 인덱스가 설치된 상태가 유지된다. 필요하면 `--employee-id E2027001`로 상세 바인드를 별도 보고서에 측정한다.
- 전체 점수 동등성과 정렬은 최초 A 출력에 대해 검증한다. C의 실제 계획에 MV 접근이 있고 변경→갱신→원복이 확인된 보고서만 게시할 수 있다. 갱신 검증에는 같은 조회 범위에서 **미확정 회차의 2~4점 항목 한 건**이 필요하다. CLI는 한 값을 임시로 변경하고 두 차례 전체 갱신을 수행해 복원한다.
- 원본 보고서에는 SQL 해시, 합성 데이터 바인드, 모든 샘플, 실제 계획, 갱신 및 할당 공간이 있다. 통계 수집 불가 값은 NULL이다. 웹용 파일은 게시 검증을 통과한 요약과 실행계획 링크를 담는다. 기존 게시 파일을 재생성할 때는 세 실험을 함께 넘긴다.
- Oracle Free 26ai 설치에서 MV 권한과 `BUILD IMMEDIATE / REFRESH COMPLETE ON DEMAND` 지원은 C가 실제로 성공하고 `DISPLAY_CURSOR`에 MV 사용이 나타날 때 확인된 것으로 기록한다. 결과가 실패하면 부분 보고서를 남긴다. [Oracle MV 갱신 모드](https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/CREATE-MATERIALIZED-VIEW.html)

### ORA-06550과 비공개 보고서

`--apply`는 DDL 및 평점 변경 전에 `SYS.DBMS_SNAPSHOT.REFRESH` 호출을 실행하지 않고 컴파일한다. Oracle의 공개 동의어 `DBMS_MVIEW`는 `SYS.DBMS_SNAPSHOT`을 가리킨다. `SYS.DBMS_MVIEW`로 호출하면 `ORA-06550 / PLS-00201`이 생길 수 있다. 기존 계정에서 바른 이름으로 컴파일·갱신이 성공하면 추가 GRANT가 필요 없다. 올바른 이름에 대한 실행 권한이 실제로 없을 때만 DBA가 승인된 PDB에서 `GRANT EXECUTE ON SYS.DBMS_SNAPSHOT TO DBPROJECT_PERF;`를 적용한다. [Oracle DBMS_MVIEW](https://docs.oracle.com/en/database/oracle/oracle-database/26/arpls/DBMS_MVIEW.html)

Oracle 예외 발생 시 비공개 보고서의 `failure`에 실험 단계, 작업, 코드, 정제한 메시지와 확인 가능한 PL/SQL 위치를 기록한다. 첫 오류와 원복 중 오류가 함께 발생하면 원복 오류는 `maintenance.restore_error`에 따로 남는다. Windows PowerShell에서는 파일을 UTF-8 원문 문자열로 읽어 파싱할 수 있다.

```powershell
$report = ConvertFrom-Json -InputObject (Get-Content -LiteralPath 'performance/results/medium.json' -Raw -Encoding UTF8)
$report.error
$report.maintenance
```

### 커서와 접근 경로 확인

실행마다 SQL 주석에 고유 태그를 붙인다. A와 B는 태그까지 동일한 SQL과 바인드를 공유한다. SQL 실행 직후 `V$SESSION.PREV_SQL_ID`와 child를 참고하고, 태그·전체 SQL 텍스트가 일치하는 `V$SQL`의 child별 `EXECUTIONS`와 `END_OF_FETCH_COUNT` 증가분으로 이번에 끝까지 가져온 child를 확인한다. 이전 SQL ID가 다른 문장을 가리켜도 증가분이 맞는 child가 하나인 경우 그 child를 사용할 수 있다. 통계 조회는 측정 시간에서 제외한다. [Oracle V$SESSION](https://docs.oracle.com/en/database/oracle/oracle-database/26/refrn/V-SESSION.html) · [Oracle V$SQL](https://docs.oracle.com/en/database/oracle/oracle-database/26/refrn/V-SQL.html)

계획 행은 SQL ID·child·child 주소·Plan Hash로 조회한다. `DISPLAY_CURSOR`가 반환한 SQL ID·child·Plan Hash도 대조한다. Buffers와 Reads는 ID 0의 마지막 실행 통계로 집계한다. `LAST_STARTS`가 양수인 접근만 판정에 사용한다. 기준선은 `프로젝트평가` 테이블 접근이나 기존 인덱스 목록에서 확인한 해당 테이블의 인덱스 접근을 인정한다. 후보 인덱스 사용 여부는 B의 마지막 반복 계획 기준이다. [Oracle 실행 통계](https://docs.oracle.com/en/database/oracle/oracle-database/26/refrn/V-SQL_PLAN_STATISTICS_ALL.html)

| 비공개 보고서 `stats_issue` 또는 단계 오류 | 확인할 항목 |
| --- | --- |
| `permission_denied` | `stats_step`의 뷰 또는 `DISPLAY_CURSOR` 권한을 확인한다. 에러 코드가 제공되면 `stats_error`에 기록한다. |
| `cursor_not_in_v_sql` / `sql_text_mismatch` | 태그가 있는 캐시 커서 부재 또는 전체 SQL 불일치다. `previous_sql_id`와 `previous_child`도 대조한다. |
| `cursor_snapshot_missing` / `cursor_execution_unconfirmed` / `cursor_execution_ambiguous` | 실행 전후 child 카운터로 이번 실행을 하나로 특정하지 못했다. 같은 스키마의 동시 실험 여부를 확인한다. |
| `cursor_plan_missing` / `display_cursor_unverified` | child는 식별됐으나 계획 행이 없거나 출력의 SQL ID·child·해시를 확인하지 못했다. |
| `last_root_stats_unavailable` / `output_rows_mismatch` | 루트 통계를 제공받지 못했거나 반환 행 수와 통계가 일치하지 않았다. |
| 실제 객체 접근 확인 실패 | `last_operations`의 소유자·객체·연산·`starts`를 인덱스 목록과 대조한다. |

## 4. SQL 재작성 실험 재현과 정적 게시

승인된 `FREEPDB1`에서 `DBPROJECT_PERF_REWRITE`는 대규모와 같은 500명 합성 데이터를 갖춘 격리 복제본을 사용한다. 빈 상태에서 새로 구축하는 경우 DBA가 필요한 생성·통계 조회 권한을 재작성 소유자에 부여하고 `01 → 02 → 05 확대 적재 → 03 → 06 통계 수집`을 적용한다. [05 확대 적재](sql/05_scale_large.sql)와 [06 통계 수집](sql/06_gather_large_stats.sql)의 소유자 가드는 `DBPROJECT_PERF_LARGE` 전용이다. 재작성용 배포본에서만 소유자 검사, 객체 한정자, 통계 수집 대상을 `DBPROJECT_PERF_REWRITE`로 검토·변경해 적용한다. 시작 상태에는 후보 인덱스와 MV가 없어야 한다. `DBPROJECT_PERF_LARGE`는 입력 지문 확인에만 읽기 전용으로 사용한다.

승인된 두 로컬 자격증명 JSON에 `user`, `password`, `dsn` 필드를 넣는다. 파일은 Git 밖에 둔다. 저장소 루트에서 시작한 뒤 출력 경로를 임시 폴더로 전환하면 기존 원본 JSON을 유지할 수 있다. 이 실험은 재작성 스키마에 후보 인덱스를 생성한다.

```powershell
$siProjectRoot = (Get-Location).Path
$siRunDirectory = Join-Path $env:TEMP ('si-rewrite-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
$env:PYTHONPATH = $siProjectRoot
New-Item -ItemType Directory -Path $siRunDirectory | Out-Null
Push-Location $siRunDirectory
try {
    & "$siProjectRoot/backend/.venv/Scripts/python.exe" -m performance.index_rewrite `
        --rewrite-credentials '<로컬 재작성 계정 JSON 절대경로>' `
        --large-credentials '<로컬 대규모 계정 JSON 절대경로>'
} finally {
    Pop-Location
}
```

새 보고서를 게시할 경우 출력의 두 JSON과 실행계획 TXT를 별도 게시 작업 복사본의 `performance/results/`에 준비한다. A~F 계획은 JSON 각 단계의 `last_plan`에서 문자와 정렬을 보존해 UTF-8로 추출하고 위 표의 이름으로 저장한다. 현재 보존된 JSON·TXT의 정적 재게시에는 아래 명령을 사용한다. 게시 명령은 Oracle에 접속하지 않는다.

```powershell
.\backend\.venv\Scripts\python.exe -m performance.benchmark publish performance/results/medium.json performance/results/large_all.json performance/results/large_employee.json
.\backend\.venv\Scripts\python.exe -m performance.publish_index_rewrite
```

[기존 실험 게시 JSON](../frontend/public/performance-results.json) · [재작성 게시 JSON](../frontend/public/performance-rewrite-results.json) · [재작성 게시 도구](publish_index_rewrite.py)

## 5. 초기화와 테스트

```powershell
.\backend\.venv\Scripts\python.exe -m performance.benchmark cleanup --apply
.\backend\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider performance/tests
```

cleanup은 실험 스키마의 후보 인덱스와 MV 두 이름만 제거한다. 갱신이 중단돼 `maintenance.probe_recovery`가 남으면 먼저 비공개 보고서를 백업하고 합성 키의 현재 값과 기록된 원값을 대조한다. 필요한 경우 해당 평점을 복원한 뒤 기준선·MV 결과와 무결성을 확인한다. 재측정을 위한 두 파생 객체 정리는 원본 데이터 상태를 확인한 뒤 진행한다. 강제 종료나 접속 손실에 대비해 단계 4 이후의 실험 스키마 스냅샷을 보관한다. 규모를 바꿀 때는 그 크기의 초기 스냅샷을 복원하거나 순서 1~4로 새 실험 복제본을 준비한다. 보호 대상과 실험 데이터가 같은 PDB에 있으면 실험 스키마 범위만 복구한다.

Mock 테스트는 SQLite 메모리 데이터와 드라이버 모의를 사용한다. 실험 계정이 준비되면 셸의 `RUN_ORACLE_PERF_TESTS=1`과 `PERF_TEST_ROUND_ID`로 읽기 전용 통합 테스트를 실행할 수 있다. 실제 인덱스·MV 비교와 갱신 검증은 별도의 CLI `run --apply`로 수행한다.
