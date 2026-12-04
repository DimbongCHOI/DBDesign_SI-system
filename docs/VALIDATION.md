# 데이터 및 업무규칙 검증

최종 구축은 PK·FK·UNIQUE·CHECK와 `DBP_BR`·트리거 22개를 함께 사용한다. 아래 명세는 구축 DDL과 04의 검사 코드를 기준으로 한다. 배정 트리거는 중복 기간 투입률과 충원 인원을 검사하고 승인 인원 충족 시 자동 완료한다. B09 위반의 애플리케이션 오류 코드는 `ORA-20509`다. [업무규칙 DDL](../database/schema/03_DDL_업무규칙_구현.sql) · [테이블별 제약조건](DATABASE.md#27개-테이블의-컬럼과-제약조건)

## B01~B30 검사 목록

| 코드 | 확인하는 위반 | 코드 | 확인하는 위반 |
| --- | --- | --- | --- |
| B01 | 직원구분-서브타입 불일치 | B16 | 평가회차 기간 중복 (쌍) |
| B02 | 퇴사 후 남아 있는 투입 | B17 | 등록된 평가회차 가중치 4종/합계 위반 |
| B03 | 외부경력 종료일이 입사일 이후 | B18 | 프로젝트평가 대상/시점 불일치 |
| B04 | 인력계획이 프로젝트 기간 밖 | B19 | 평가유형-서브타입 불일치 |
| B05 | 투입요청 요청자가 해당 시점 PM 아님 | B20 | 고객평가 의뢰 미회신/프로젝트 불일치 |
| B06 | 중단/종료 뒤 생성된 투입요청 | B21 | 동일 의뢰의 동일인 고객평가 중복 |
| B07 | 재직 아닌 직원의 새 투입 | B22 | PM평가자 자격/피평가자 PM 불가 위반 |
| B08 | 투입 기간 프로젝트 범위 이탈 | B23 | 동료평가자 자격/자기 자신 평가 |
| B09 | 동시 투입률 100% 초과 시점 | B24 | 동일 프로젝트-동일직원 자기평가 중복 |
| B10 | 동일 기간 PM 중복 | B25 | 확정 회차의 평가항목 결과 누락 |
| B11 | 일반 투입의 요청번호 누락 | B26 | 완료 프로젝트의 열린/미래 투입 |
| B12 | 투입과 요청의 프로젝트/직무/비율 불일치 | B27 | 평가 결과가 0개 또는 미완성 |
| B13 | 요청별 실제 투입인원 승인 초과 | B28 | 요청 처리자 중 경영관리직원 아님 |
| B14 | 충원완료인데 승인인원 미달 | B29 | 퇴사·휴직 직원의 진행중 배정 |
| B15 | 고객평가의뢰-발주처/PM 관계 불일치 | B30 | 고객사담당자 전화/이메일 둘 다 없음 |

## 설치 후 확인

| SQL | 확인하는 내용 | 실행 범위 |
| --- | --- | --- |
| [04 데이터 정합성](../database/validation/04_데이터_정합성_검증.sql) | B01~B30 위반 건수, B09 및 B11 상세 | 읽기 전용 |
| [05 제약조건 테스트](../database/validation/05_제약조건_테스트.sql) | PK·UNIQUE·NOT NULL·FK·CHECK 음성 테스트 10개 | 승인된 격리 환경, 사례별 SAVEPOINT 복구 |
| [06 업무규칙 테스트](../database/validation/06_업무규칙_테스트.sql) | 자동 충원, 프로젝트 생명주기, 휴직·퇴사, 평가 확정·계정 제한 | 승인된 격리 환경, 테스트 DML과 롤백 |
| [07 현실성 및 정합성](../database/validation/07_현실성_및_정합성_추가검증.sql) | 기본 시드 건수·경력·배정 분포 및 일별 PM 공백 | 읽기 전용, 2026년 시드 기대값 |
| [08 최종 상태와 PM 공백](../database/validation/08_최종_설치상태_및_PM_공백_조회.sql) | 패키지·트리거·오류 카탈로그와 PM 이력·공백 | 읽기 전용 |
| [09 요청별 중복 배정 검증](../database/validation/09_요청별_개발자_중복배정_검증.sql) | 동일인 배정 시도, 정상 배정, 자동 완료와 원복 | `DEMO_RESTORE_CHECK` 검증 사례 |

## 동일 요청의 중복 배정

기존 FastAPI는 한 요청에 이미 배정된 직원을 거부했다. 직접 SQL에서는 같은 개발자의 기간이 겹치지 않는 경우 두 행을 추가해 그 두 행만으로 `충원완료`에 도달할 수 있었다. 요청과 직원이 연결된 기존 중복 그룹은 `DBPROJECT`, `DBPROJECT_DEMO`, `DEMO_RESTORE_CHECK` 모두 0개였다. 반면 요청번호가 NULL인 정상 배정에서 같은 직원이 반복되는 그룹은 각 10개였다.

함수 기반 고유 인덱스 `UQ_ASSIGN_REQ_EMP`는 요청번호가 존재할 때만 `(요청번호, 직원번호)`를 키로 만든다. 요청번호가 NULL이면 두 표현식 모두 NULL이므로 정상 PM 배정이 유지된다. `DEMO_RESTORE_CHECK`에서 다음 동작을 먼저 검증했다. [마이그레이션 SQL](../database/migrations/01_UQ_ASSIGN_REQ_EMP.sql) · [격리 Oracle 검증 원본](../performance/results/assignment_uniqueness_oracle.json)

| Oracle 검증 | 실제 결과 |
| --- | --- |
| 직접 SQL 동일 요청·동일 직원 재배정 | `ORA-00001 (DEMO_RESTORE_CHECK.UQ_ASSIGN_REQ_EMP)` |
| 같은 요청에 서로 다른 개발자, 다른 요청에 같은 개발자, 요청번호 NULL인 정상 배정 | 모두 성공 |
| 승인 인원을 채운 정상 배정 | `충원완료`, 기존 승인 정보 유지 |
| DDL 전후 객체 | 제약조건 203 → 203, 인덱스 36 → 37, 활성 트리거 22 유지 |
| 원복 이후 | SAVEPOINT 복구 전후 27개 테이블 지문 일치, B01~B30 위반 0건 |

2026년 12월 4일, 변경 전 스키마별 Data Pump 백업을 확보하고 별도 소유자 세션에서 **`DBPROJECT` → `DBPROJECT_DEMO`** 순서로 적용했다. 두 스키마에서 동일한 두 CASE 표현식과 `FUNCTION-BASED NORMAL / UNIQUE / VALID / VISIBLE`을 확인했다.

| 적용 전후 검증 | DBPROJECT | DBPROJECT_DEMO |
| --- | --- | --- |
| 인덱스 | 36 → 37 | 36 → 37 |
| 전체 제약조건 / 선언적 UNIQUE | 203 / 9 유지 | 203 / 9 유지 |
| 활성 / 비활성 트리거, INVALID 객체 | 22 / 0, 0 | 22 / 0, 0 |
| 사용자 컬럼 / 시스템 숨김 컬럼 | 128 유지 / 0 → 2 | 128 유지 / 0 → 2 |
| 27개 테이블 행 수·데이터 지문 | 일치 | 일치 |
| 요청번호 NULL인 배정 | 30행·지문 일치 | 30행·지문 일치 |
| 연결 중복 그룹 / B01~B30 위반 | 0 / 0 | 0 / 0 |

직접 INSERT 차단은 위 격리 시나리오의 실측이며, 실제 적용 스키마에서는 메타데이터와 읽기 전용 정합성을 확인했다. `DBPROJECT_SUBMISSION_CHECK`에서 최신 01 → 02 → 03 → 04를 직접 실행해 직원 100명·개발자 70명, 인덱스 37개와 `VALID` 상태, 활성 트리거 22개, B01~B30 위반 0건을 재현했다. [최신 구축 순서](DATABASE.md#구축-순서)

모의 API 회귀는 고유성 오류를 HTTP 409로 처리하고 DB 내부 식별자를 숨기는 동작을 검증한다. 같은 변경을 이전 구축본에 적용할 때는 대상·중복 건수·백업을 확인하고 DDL을 독립 세션에서 실행한다. 인덱스를 제거해야 하는 경우 별도 승인 후 해당 소유자에서 `DROP INDEX UQ_ASSIGN_REQ_EMP`를 사용한다. [API 테스트](../backend/tests/test_staffing.py)

## 시연과 복구 증거

| 검증 수준 | 보존된 증거 |
| --- | --- |
| 모의 백엔드 | 두 역할 인증, 일부 승인, 추천, 1차 배정 후 충원중, 최종 자동 완료 응답, 무권한·중복 거부와 롤백 |
| 실제 Oracle 읽기 | 완료 이력 1000000번의 승인 2명·실배정 2명. 2026년 두 평가회차를 각각 100명, 평가 256·항목 512건과 비교하고 SQL 결과를 독립 유리수 산식과 대조 |
| 실제 Oracle 쓰기 시연 및 수동 검증 | 신규 요청 1건·개발자 배정 2건의 시연과 B09 차단을 캡처. 시연 완료 이력과 테스트 픽스처를 별도로 보존 |
| 로컬 복구 기록 | `DBPROJECT_DEMO` 요청 137건·배정 192건, 백업 복제본과 27개 테이블 일치, B01~B30 위반 0건, 유효·활성 트리거 22개와 비활성·미검증 제약조건 0개. 쓰기 거부 503, 기존 이력 조회 200과 철회한 시연 요청 조회 404 확인 |
| 실제 성능 검증 | 네 실험의 결과 동일성, 실행계획 및 기존 MV 갱신·원복을 별도 스키마에서 검증 |

복구 원본인 `demo_schema.dmp`, `baseline.json`, `recovery_notes_ko.txt`와 `rollback_verified.json`은 로컬 백업 영역에 보존한다. 시연 환경과 성능용 2027년 1001회차는 별도 데이터다. [충원 Oracle 테스트](../backend/tests/test_demo_oracle.py) · [평가 Oracle 테스트](../backend/tests/test_evaluation_oracle.py) · [성능 결과](../performance/README.md)

## 로컬 검증 명령

README 절차로 의존성을 준비한 뒤 저장소 루트에서 실행한다.

```powershell
$env:PYTHONPATH = 'backend'
$env:DEMO_ALLOW_WRITES = 'false'
.\backend\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider backend/tests performance/tests
Set-Location frontend
npm.cmd run build
```

기본 테스트는 Oracle 통합 테스트를 선택적으로 건너뛴다. 승인된 읽기 전용 시연 연결이 준비된 경우 `RUN_ORACLE_DEMO_TESTS=1`, `RUN_ORACLE_EVALUATION_TESTS=1`, `RUN_ORACLE_ASSIGNMENT_TESTS=1`로 해당 모듈을 실행할 수 있다. 성능 통합 조회는 `RUN_ORACLE_PERF_TESTS=1`을 사용하는 별도 실험 환경이다. 벤치마크의 `--apply` 실행에는 DDL과 갱신 검증이 들어간다. [테스트와 실측 구분](../performance/README.md)

기본 Oracle 연결의 객체와 SELECT 권한을 진단하려면 `backend`에서 `..venv\Scripts\python.exe -m app.oracle_diagnostics --schema DBPROJECT`를 실행한다. 종료 코드 0은 완료, 1은 접속·실행 실패, 2는 누락·유효성·권한 점검 항목이다. 연결 상태와 기본 SQL 진단은 `/api/health` 및 `/api/health/database`에서 확인한다. [읽기 전용 진단 구현](../backend/app/oracle_diagnostics.py)
