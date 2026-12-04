# 데이터베이스 설계와 구축

구축 기준은 최종 DDL·합성 DML·PL/SQL이다. 구축 단계의 선언을 집계하면 **27개 테이블, 128개 컬럼, PK 27개, FK 38개, UNIQUE 9개, 명시적 CHECK 49개**다. CHECK 집계에서 `NOT NULL`은 제외한다. 이전 설계안의 25개 테이블 ERD는 설계 이력이다. [최종 DDL](../database/schema/01_DDL_테이블_및_제약조건_생성.sql)

## 스키마별 역할

프로젝트는 하나의 Oracle Free 26ai 데이터베이스에서 소유자 스키마를 용도별로 분리했다.

| 스키마 | 역할 |
| --- | --- |
| `DBPROJECT` | 최종 구축 원본 |
| `DBPROJECT_DEMO` | React·FastAPI의 실제 기능 시연 |
| `DBPROJECT_PERF` | 중규모 Baseline/Index/MV 실험 |
| `DBPROJECT_PERF_LARGE` | 대규모 전체 직원 및 직원 1명 Baseline/Index/MV 실험 |
| `DBPROJECT_PERF_REWRITE` | 대규모 SQL 재작성과 후보 복합 인덱스 A~F 실험 |
| `DEMO_RESTORE_CHECK` | 백업 복구 점검과 요청별 고유성 검증 |

## 관계 모델과 정규화

- `직원`과 4개 직원 서브타입은 PK와 FK를 공유한다. 공통 속성은 `직원`, 개발자 기술등급이나 경영관리직원의 직책은 해당 서브타입에 둔다.
- `보유기술(직원번호, 기술번호)`과 `프로젝트요구기술(프로젝트번호, 기술번호)`이 다대다 관계를 해소한다. 기술명은 `기술`에서 관리하고, 직원별 숙련도와 프로젝트별 필수·우대 구분은 각 관계의 속성이다.
- `프로젝트인력계획`은 계획, `투입요청`은 요청·승인, `프로젝트투입`은 실제 인력과 기간을 저장한다. 투입의 요청 FK는 승인 경로를 추적하면서 요청 없이 기록하는 정상 PM 배정을 허용한다.
- 프로젝트투입의 `UQ_ASSIGN_REQ_EMP`는 요청번호가 있는 행의 요청번호·직원번호 조합을 고유하게 유지한다. 요청번호가 비어 있으면 두 CASE 표현식의 결과가 모두 NULL이다. 사용자 컬럼 128개와 선언적 UNIQUE 9개는 유지된다. [적용 및 객체 검증](VALIDATION.md#동일-요청의-중복-배정)
- `프로젝트평가`는 모든 유형이 공유하는 평가 일자·피평가자·회차를 저장한다. 고객·PM·동료·자기 서브타입은 평가 경로를, `평가항목결과`는 평가번호·항목별 평점을 저장한다. `평가유형가중치(회차번호, 평가유형)`는 회차의 저장 정책을 분리한다.

묶음 속성을 엔터티 또는 관계 테이블로 분리해 기술명, 직무명, 회차 가중치의 반복 저장을 줄인다. PK·FK·UNIQUE·CHECK는 행과 참조 무결성을, `DBP_BR`과 트리거는 기간 중복, 서브타입 일치, 승인·평가 확정처럼 여러 행이나 테이블이 필요한 규칙을 담당한다. [B01~B30 검증](VALIDATION.md)

## 기본 업무 데이터와 실험 데이터

Problem Description과 프로젝트 분석 보고서 및 요구사항 정의서의 회사 규모는 직원 100명(개발자 70명, 마케팅·경영관리·연구개발 30명), 월평균 수행 프로젝트 약 10개다. 기본 합성 시드는 이 규모를 반영한다. 확대 데이터는 동일한 평가 구조에서 조회 성능을 비교하기 위한 별도 데이터셋이다.

| 항목 | 기본 업무 데이터 | 중규모 실험 | 대규모 실험 |
| --- | ---: | ---: | ---: |
| 직원 | 100 | 170 | 500 |
| 개발자 | 70 | 140 | 470 |
| 프로젝트평가 | 512 | 12,800 | 100,864 |
| 평가항목결과 | 1,024 | 25,600 | 201,728 |

[기본 시드](../database/seed/02_DML_테스트_데이터_삽입.sql) · [중규모 확대](../performance/sql/02_scale_seed.sql) · [대규모 확대](../performance/sql/05_scale_large.sql) · [실험 기록](../performance/README.md)

## 구축 순서

기존 원본에는 아래 설치 스크립트를 실행하지 않는다. DBA가 승인한 **빈 격리 PDB 스키마**에서 소유자·현재 스키마를 확인한 뒤 적용한다.

| 순서 | SQL | 내용 |
| --- | --- | --- |
| 01 | [테이블 및 제약조건 DDL](../database/schema/01_DDL_테이블_및_제약조건_생성.sql) | 테이블, 선언적 제약조건, `UQ_ASSIGN_REQ_EMP`, 직원번호 시퀀스와 초기 채번 트리거 |
| 02 | [합성 시드 DML](../database/seed/02_DML_테스트_데이터_삽입.sql) | 초기 채번 상태에서 합성 데이터 적재. 적재 검증 통과 후 커밋 |
| 03 | [업무규칙 DDL](../database/schema/03_DDL_업무규칙_구현.sql) | `DBP_BR` 명세·본문과 최종 트리거 22개 설치. 초기 직원 트리거 교체, 컴파일 오류와 `check_all` 확인 |
| 04 | [데이터 정합성 조회](../database/validation/04_데이터_정합성_검증.sql) | B01~B30 읽기 전용 검증 |

- **시연** · 신규 계정 준비 시 DBA가 [01 관리자 검토](../database/demo/01_admin_review.sql)를 먼저 사용한다. 03 이후 시연 전용 소유자에서 [02 요청·배정 시퀀스](../database/demo/02_sequence_review.sql)를 최초 한 번 적용한다. 두 시퀀스의 시작값은 1,000,000이며 캐시·롤백으로 번호가 건너뛸 수 있다. 기존 이력이 있을 때는 설치 스크립트의 충돌 검사와 보존된 시퀀스 상태를 확인한다. [시연 설정과 복구](USER_GUIDE.md)
- **성능** · 중규모는 02 직후 확대 시드, 03 이후 통계를 적용한다. 대규모와 재작성 복제본은 02 직후 500명 확대 시드, 03 이후 대규모 통계 수집을 진행한다. [실험 스키마별 순서](../performance/README.md)
- **확인** · 04·07·08로 데이터와 객체 상태를 읽고, 05·06 및 09는 범위와 DML을 검토한 격리 스키마에서 실행한다. [검증 SQL과 적용 범위](VALIDATION.md)
- **기존 DB 업그레이드** · [고유 인덱스 마이그레이션](../database/migrations/01_UQ_ASSIGN_REQ_EMP.sql)은 이전 구축본에만 사용한다. 소유자·중복·동일 정의 여부·복구 백업을 먼저 확인한다. 최신 01로 신규 구축하면 인덱스가 이미 생성된다.

02 기본 시드의 기대값은 직원 100명(개발자 70명), 프로젝트 30개, 요청 136건, 투입 190건, 고객평가 의뢰 16건, 평가 512건, 평가항목결과 1,024건이다. 시연 직전 백업의 요청 137건·투입 192건은 기존 이력을 포함한 별도 시점의 값이다. DDL에는 Oracle의 암묵적 커밋이 적용된다. 설치 중 오류가 나면 실제 생성 상태를 먼저 조회한다. [기본 시드 검증](../database/validation/07_현실성_및_정합성_추가검증.sql) · [시연 백업 검증](VALIDATION.md#시연과-복구-증거)

시드는 합성 이름·연락처와 `example.invalid` 메일을 생성한다. 식별자 컬럼에는 테스트 표식과 합성 입력의 해시를 저장하고, 초기 비밀번호해시는 업무 인증에 사용하지 않는다. 실데이터 도입 시 개인정보 암호화·키 관리·실서비스 인증은 별도 구현 범위다. [합성 시드](../database/seed/02_DML_테스트_데이터_삽입.sql) · [시연 인증 구조](ARCHITECTURE.md)

## 27개 테이블의 컬럼과 제약조건

컬럼별 데이터 타입, 명시적 `NOT NULL`과 `DEFAULT`를 DDL 표기 그대로 적었다. PK 컬럼은 별도 `NOT NULL` 표기가 없어도 필수다. 그 외 필수 표시가 없는 컬럼은 NULL을 허용하되, 상태별 CHECK 및 트리거의 추가 조건이 적용된다. FK의 자식·부모 컬럼 순서와 `"로그인ID"`, `"담당PM투입번호"`의 인용부호를 유지했다. 최신 DDL의 별도 인덱스 정의는 `UQ_ASSIGN_REQ_EMP`다. Oracle이 PK·UNIQUE를 지원하도록 생성한 인덱스도 실제 객체 수에 포함된다. [테이블 및 제약조건 DDL](../database/schema/01_DDL_테이블_및_제약조건_생성.sql)

### 인사·기준정보

#### `직원`

`직원번호 VARCHAR2(8)`, `직원명 VARCHAR2(50) NOT NULL`, `주민등록번호 VARCHAR2(256) NOT NULL`, `주민등록번호해시 CHAR(64) NOT NULL`, `최종학력 VARCHAR2(50) NOT NULL`, `이메일 VARCHAR2(100)`, `전화번호 VARCHAR2(20)`, `입사일 DATE NOT NULL`, `재직상태 VARCHAR2(10) DEFAULT '재직' NOT NULL`, `퇴사일 DATE`, `직원구분 VARCHAR2(30) NOT NULL`

- PK `PK_직원` `(직원번호)`
- UNIQUE `UQ_직원_주민등록번호해시` `(주민등록번호해시)`
- CHECK
  - `CK_직원_번호형식` `(REGEXP_LIKE(직원번호,'^E[0-9]{7}$'))`
  - `CK_직원_입사연도` `(SUBSTR(직원번호,2,4)=TO_CHAR(입사일,'YYYY'))`
  - `CK_직원_최종학력` `(최종학력 IN ('고졸','전문학사','학사','석사','박사'))`
  - `CK_직원_재직상태` `(재직상태 IN ('재직','휴직','퇴사'))`
  - `CK_직원_직원구분` `(직원구분 IN ('개발자','마케팅직원','경영관리직원','연구개발직원'))`
  - `CK_직원_퇴사일필수` `((재직상태='퇴사' AND 퇴사일 IS NOT NULL) OR (재직상태<>'퇴사' AND 퇴사일 IS NULL))`
  - `CK_직원_퇴사일순서` `(퇴사일 IS NULL OR 퇴사일>=입사일)`

#### `기술`

`기술번호 NUMBER(10)`, `기술명 VARCHAR2(100) NOT NULL`

- PK `PK_기술` `(기술번호)`
- UNIQUE `UQ_기술_기술명` `(기술명)`

#### `발주처`

`발주처번호 NUMBER(10)`, `발주처명 VARCHAR2(100) NOT NULL`, `대표연락처 VARCHAR2(20)`

- PK `PK_발주처` `(발주처번호)`

#### `직무`

`직무번호 NUMBER(10)`, `직무명 VARCHAR2(40) NOT NULL`

- PK `PK_직무` `(직무번호)`
- UNIQUE `UQ_직무_직무명` `(직무명)`

#### `평가회차`

`회차번호 NUMBER(10)`, `연도 NUMBER(4) NOT NULL`, `회차구분 VARCHAR2(10) NOT NULL`, `시작일 DATE NOT NULL`, `종료일 DATE NOT NULL`, `확정여부 CHAR(1) DEFAULT 'N' NOT NULL`, `확정일시 TIMESTAMP`

- PK `PK_평가회차` `(회차번호)`
- UNIQUE `UQ_평가회차_연도구분` `(연도,회차구분)`
- CHECK
  - `CK_평가회차_회차구분` `(회차구분 IN ('상반기','하반기'))`
  - `CK_평가회차_기간` `(종료일>=시작일)`
  - `CK_평가회차_연도` `(연도=EXTRACT(YEAR FROM 시작일))`
  - `CK_평가회차_확정여부` `(확정여부 IN ('Y','N'))`
  - `CK_평가회차_확정일시` `((확정여부='Y' AND 확정일시 IS NOT NULL) OR (확정여부='N' AND 확정일시 IS NULL))`

#### `평가항목`

`평가항목번호 NUMBER(10)`, `평가항목명 VARCHAR2(50) NOT NULL`

- PK `PK_평가항목` `(평가항목번호)`
- UNIQUE `UQ_평가항목_평가항목명` `(평가항목명)`

#### `개발자`

`직원번호 VARCHAR2(8)`, `기술등급 VARCHAR2(10) NOT NULL`

- PK `PK_개발자` `(직원번호)`
- FK `FK_개발자_직원` `(직원번호) REFERENCES 직원(직원번호)`
- CHECK `CK_개발자_기술등급` `(기술등급 IN ('초급','중급','고급','특급'))`

#### `마케팅직원`

`직원번호 VARCHAR2(8)`, `담당영역 VARCHAR2(100) NOT NULL`

- PK `PK_마케팅직원` `(직원번호)`
- FK `FK_마케팅직원_직원` `(직원번호) REFERENCES 직원(직원번호)`

#### `경영관리직원`

`직원번호 VARCHAR2(8)`, `직책 VARCHAR2(100) NOT NULL`

- PK `PK_경영관리직원` `(직원번호)`
- FK `FK_경영관리직원_직원` `(직원번호) REFERENCES 직원(직원번호)`

#### `연구개발직원`

`직원번호 VARCHAR2(8)`, `연구분야 VARCHAR2(100) NOT NULL`

- PK `PK_연구개발직원` `(직원번호)`
- FK `FK_연구개발직원_직원` `(직원번호) REFERENCES 직원(직원번호)`

#### `계정`

`직원번호 VARCHAR2(8)`, `"로그인ID" VARCHAR2(50) NOT NULL`, `비밀번호해시 VARCHAR2(255) NOT NULL`, `시스템권한 VARCHAR2(10) DEFAULT 'EMPLOYEE' NOT NULL`, `로그인실패횟수 NUMBER(2) DEFAULT 0 NOT NULL`, `최종로그인일시 TIMESTAMP`

- PK `PK_계정` `(직원번호)`
- FK `FK_계정_직원` `(직원번호) REFERENCES 직원(직원번호)`
- UNIQUE `UQ_계정_로그인ID` `("로그인ID")`
- CHECK `CK_계정_시스템권한` `(시스템권한 IN ('ADMIN','EMPLOYEE'))`, `CK_계정_로그인실패횟수` `(로그인실패횟수>=0)`

### 경력·고객·프로젝트·충원

#### `보유기술`

`직원번호 VARCHAR2(8) NOT NULL`, `기술번호 NUMBER(10) NOT NULL`, `숙련도 VARCHAR2(10) DEFAULT '중' NOT NULL`, `경험개월수 NUMBER(4) DEFAULT 0 NOT NULL`

- PK `PK_보유기술` `(직원번호,기술번호)`
- FK `FK_보유기술_개발자` `(직원번호) REFERENCES 개발자(직원번호)`, `FK_보유기술_기술` `(기술번호) REFERENCES 기술(기술번호)`
- CHECK `CK_보유기술_숙련도` `(숙련도 IN ('상','중','하'))`, `CK_보유기술_경험개월수` `(경험개월수>=0)`

#### `외부경력`

`경력번호 NUMBER(12)`, `직원번호 VARCHAR2(8) NOT NULL`, `회사명 VARCHAR2(100) NOT NULL`, `담당직무 VARCHAR2(100)`, `근무시작일 DATE NOT NULL`, `근무종료일 DATE NOT NULL`, `담당업무 VARCHAR2(1000)`

- PK `PK_외부경력` `(경력번호)`
- FK `FK_외부경력_개발자` `(직원번호) REFERENCES 개발자(직원번호)`
- CHECK `CK_외부경력_기간` `(근무종료일>=근무시작일)`

#### `고객사담당자`

`고객사담당자번호 NUMBER(10)`, `발주처번호 NUMBER(10) NOT NULL`, `담당자명 VARCHAR2(50) NOT NULL`, `전화번호 VARCHAR2(20)`, `이메일 VARCHAR2(100)`

- PK `PK_고객사담당자` `(고객사담당자번호)`
- FK `FK_고객사담당자_발주처` `(발주처번호) REFERENCES 발주처(발주처번호)`
- CHECK `CK_고객사담당자_연락수단` `(전화번호 IS NOT NULL OR 이메일 IS NOT NULL)`

#### `프로젝트`

`프로젝트번호 VARCHAR2(8)`, `프로젝트명 VARCHAR2(200) NOT NULL`, `착수일자 DATE NOT NULL`, `종료예정일자 DATE NOT NULL`, `최초종료예정일자 DATE NOT NULL`, `종료일자 DATE`, `중단상태 VARCHAR2(10)`, `발주처번호 NUMBER(10)`

- PK `PK_프로젝트` `(프로젝트번호)`
- FK `FK_프로젝트_발주처` `(발주처번호) REFERENCES 발주처(발주처번호)`
- UNIQUE `UQ_프로젝트_계약` `(발주처번호,프로젝트명,착수일자)`
- CHECK
  - `CK_프로젝트_번호형식` `(REGEXP_LIKE(프로젝트번호,'^P[0-9]{7}$'))`
  - `CK_프로젝트_종료예정일자` `(종료예정일자>=착수일자)`
  - `CK_프로젝트_최초종료예정일자` `(최초종료예정일자>=착수일자)`
  - `CK_프로젝트_종료일자` `(종료일자 IS NULL OR 종료일자>=착수일자 OR 중단상태='취소')`
  - `CK_프로젝트_중단상태` `(중단상태 IN ('보류','취소'))`
  - `CK_프로젝트_취소종료` `(중단상태 IS NULL OR 중단상태<>'취소' OR 종료일자 IS NOT NULL)`

#### `프로젝트요구기술`

`프로젝트번호 VARCHAR2(8) NOT NULL`, `기술번호 NUMBER(10) NOT NULL`, `필수여부 VARCHAR2(10) DEFAULT '필수' NOT NULL`, `최소기술등급 VARCHAR2(10) NOT NULL`

- PK `PK_프로젝트요구기술` `(프로젝트번호,기술번호)`
- FK `FK_요구기술_프로젝트` `(프로젝트번호) REFERENCES 프로젝트(프로젝트번호)`, `FK_요구기술_기술` `(기술번호) REFERENCES 기술(기술번호)`
- CHECK `CK_요구기술_필수여부` `(필수여부 IN ('필수','우대'))`, `CK_요구기술_최소등급` `(최소기술등급 IN ('초급','중급','고급','특급'))`

#### `프로젝트인력계획`

`계획번호 NUMBER(12)`, `프로젝트번호 VARCHAR2(8) NOT NULL`, `직무번호 NUMBER(10) NOT NULL`, `계획시작일 DATE NOT NULL`, `계획종료일 DATE NOT NULL`, `필요인원 NUMBER(4) NOT NULL`, `필요투입률 NUMBER(3) DEFAULT 100 NOT NULL`, `비고 VARCHAR2(300)`

- PK `PK_프로젝트인력계획` `(계획번호)`
- FK `FK_인력계획_프로젝트` `(프로젝트번호) REFERENCES 프로젝트(프로젝트번호)`, `FK_인력계획_직무` `(직무번호) REFERENCES 직무(직무번호)`
- UNIQUE `UQ_인력계획_중복` `(프로젝트번호,직무번호,계획시작일)`
- CHECK
  - `CK_인력계획_기간` `(계획종료일>=계획시작일)`
  - `CK_인력계획_필요인원` `(필요인원>=1)`
  - `CK_인력계획_필요투입률` `(필요투입률 IN (100,50,20))`

#### `투입요청`

`요청번호 NUMBER(12)`, `프로젝트번호 VARCHAR2(8) NOT NULL`, `요청자직원번호 VARCHAR2(8) NOT NULL`, `직무번호 NUMBER(10) NOT NULL`, `필요인원 NUMBER(4) NOT NULL`, `요청시작일 DATE NOT NULL`, `요청종료일 DATE NOT NULL`, `요청투입률 NUMBER(3) NOT NULL`, `요청사유 VARCHAR2(500)`, `요청상태 VARCHAR2(20) DEFAULT '요청' NOT NULL`, `처리자직원번호 VARCHAR2(8)`, `요청일시 TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL`, `처리일시 TIMESTAMP`, `승인인원 NUMBER(4)`, `승인투입률 NUMBER(3)`, `처리의견 VARCHAR2(500)`

- PK `PK_투입요청` `(요청번호)`
- FK `FK_투입요청_프로젝트` `(프로젝트번호) REFERENCES 프로젝트(프로젝트번호)`, `FK_투입요청_요청자` `(요청자직원번호) REFERENCES 개발자(직원번호)`, `FK_투입요청_직무` `(직무번호) REFERENCES 직무(직무번호)`, `FK_투입요청_처리자` `(처리자직원번호) REFERENCES 경영관리직원(직원번호)`
- CHECK
  - `CK_투입요청_필요인원` `(필요인원>=1)`
  - `CK_투입요청_기간` `(요청종료일>=요청시작일)`
  - `CK_투입요청_요청투입률` `(요청투입률 IN (100,50,20))`
  - `CK_투입요청_요청상태` `(요청상태 IN ('요청','충원중','충원완료','반려'))`
  - `CK_투입요청_처리정보` `((요청상태='요청' AND 처리자직원번호 IS NULL AND 처리일시 IS NULL) OR (요청상태<>'요청' AND 처리자직원번호 IS NOT NULL AND 처리일시 IS NOT NULL))`
  - `CK_투입요청_승인값` `((요청상태 IN ('요청','반려') AND 승인인원 IS NULL AND 승인투입률 IS NULL) OR (요청상태 IN ('충원중','충원완료') AND 승인인원 IS NOT NULL AND 승인투입률 IS NOT NULL))`
  - `CK_투입요청_승인인원` `(승인인원 IS NULL OR 승인인원 BETWEEN 1 AND 필요인원)`
  - `CK_투입요청_승인투입률` `(승인투입률 IS NULL OR (승인투입률 IN (100,50,20) AND 승인투입률<=요청투입률))`
  - `CK_투입요청_처리의견` `(NOT (요청상태='반려' OR 승인인원<필요인원 OR 승인투입률<요청투입률) OR 처리의견 IS NOT NULL)`
  - `CK_투입요청_처리일시` `(처리일시 IS NULL OR 처리일시>=요청일시)`

#### `프로젝트투입`

`투입번호 NUMBER(12)`, `프로젝트번호 VARCHAR2(8) NOT NULL`, `직원번호 VARCHAR2(8) NOT NULL`, `직무번호 NUMBER(10) NOT NULL`, `투입시작일 DATE NOT NULL`, `투입종료일 DATE`, `투입률 NUMBER(3) DEFAULT 100 NOT NULL`, `요청번호 NUMBER(12)`

- PK `PK_프로젝트투입` `(투입번호)`
- FK `FK_투입_프로젝트` `(프로젝트번호) REFERENCES 프로젝트(프로젝트번호)`, `FK_투입_개발자` `(직원번호) REFERENCES 개발자(직원번호)`, `FK_투입_직무` `(직무번호) REFERENCES 직무(직무번호)`, `FK_투입_투입요청` `(요청번호) REFERENCES 투입요청(요청번호)`
- CHECK `CK_투입_기간` `(투입종료일 IS NULL OR 투입종료일>=투입시작일)`, `CK_투입_투입률` `(투입률 IN (100,50,20))`

### 평가

#### `고객평가의뢰`

`의뢰번호 NUMBER(12)`, `프로젝트번호 VARCHAR2(8) NOT NULL`, `고객사담당자번호 NUMBER(10) NOT NULL`, `"담당PM투입번호" NUMBER(12) NOT NULL`, `평가의뢰일자 DATE NOT NULL`, `회신일자 DATE`, `결과보고일자 DATE`

- PK `PK_고객평가의뢰` `(의뢰번호)`
- FK `FK_의뢰_프로젝트` `(프로젝트번호) REFERENCES 프로젝트(프로젝트번호)`, `FK_의뢰_고객사담당자` `(고객사담당자번호) REFERENCES 고객사담당자(고객사담당자번호)`, `FK_의뢰_담당PM` `("담당PM투입번호") REFERENCES 프로젝트투입(투입번호)`
- UNIQUE `UQ_의뢰_프로젝트담당자` `(프로젝트번호,고객사담당자번호)`
- CHECK `CK_의뢰_회신일자` `(회신일자 IS NULL OR 회신일자>=평가의뢰일자)`, `CK_의뢰_보고일자` `(결과보고일자 IS NULL OR (회신일자 IS NOT NULL AND 결과보고일자>=회신일자))`

#### `평가유형가중치`

`회차번호 NUMBER(10) NOT NULL`, `평가유형 VARCHAR2(10) NOT NULL`, `가중치 NUMBER(3) NOT NULL`

- PK `PK_평가유형가중치` `(회차번호,평가유형)`
- FK `FK_가중치_평가회차` `(회차번호) REFERENCES 평가회차(회차번호)`
- CHECK `CK_가중치_평가유형` `(평가유형 IN ('고객','PM','동료','자기'))`, `CK_가중치_범위` `(가중치 BETWEEN 0 AND 100)`

#### `프로젝트평가`

`평가번호 NUMBER(12)`, `프로젝트번호 VARCHAR2(8) NOT NULL`, `피평가자직원번호 VARCHAR2(8) NOT NULL`, `평가유형 VARCHAR2(10) NOT NULL`, `평가일자 DATE NOT NULL`, `회차번호 NUMBER(10) NOT NULL`

- PK `PK_프로젝트평가` `(평가번호)`
- FK `FK_평가_프로젝트` `(프로젝트번호) REFERENCES 프로젝트(프로젝트번호)`, `FK_평가_개발자` `(피평가자직원번호) REFERENCES 개발자(직원번호)`, `FK_평가_평가회차` `(회차번호) REFERENCES 평가회차(회차번호)`
- CHECK `CK_평가_평가유형` `(평가유형 IN ('고객','PM','동료','자기'))`

#### `고객평가`

`평가번호 NUMBER(12)`, `의뢰번호 NUMBER(12) NOT NULL`

- PK `PK_고객평가` `(평가번호)`
- FK `FK_고객평가_프로젝트평가` `(평가번호) REFERENCES 프로젝트평가(평가번호)`, `FK_고객평가_의뢰` `(의뢰번호) REFERENCES 고객평가의뢰(의뢰번호)`

#### `PM평가`

`평가번호 NUMBER(12)`, `평가자투입번호 NUMBER(12) NOT NULL`

- PK `PK_PM평가` `(평가번호)`
- FK `FK_PM평가_프로젝트평가` `(평가번호) REFERENCES 프로젝트평가(평가번호)`, `FK_PM평가_투입` `(평가자투입번호) REFERENCES 프로젝트투입(투입번호)`

#### `동료평가`

`평가번호 NUMBER(12)`, `평가자투입번호 NUMBER(12) NOT NULL`

- PK `PK_동료평가` `(평가번호)`
- FK `FK_동료평가_프로젝트평가` `(평가번호) REFERENCES 프로젝트평가(평가번호)`, `FK_동료평가_투입` `(평가자투입번호) REFERENCES 프로젝트투입(투입번호)`

#### `자기평가`

`평가번호 NUMBER(12)`

- PK `PK_자기평가` `(평가번호)`
- FK `FK_자기평가_프로젝트평가` `(평가번호) REFERENCES 프로젝트평가(평가번호)`

#### `평가항목결과`

`평가번호 NUMBER(12) NOT NULL`, `평가항목번호 NUMBER(10) NOT NULL`, `평점 NUMBER(1) NOT NULL`, `평가내용 VARCHAR2(1000)`

- PK `PK_평가항목결과` `(평가번호,평가항목번호)`
- FK `FK_결과_프로젝트평가` `(평가번호) REFERENCES 프로젝트평가(평가번호)`, `FK_결과_평가항목` `(평가항목번호) REFERENCES 평가항목(평가항목번호)`
- CHECK `CK_결과_평점` `(평점 BETWEEN 1 AND 5)`, `CK_결과_평가내용` `(평점 BETWEEN 2 AND 4 OR 평가내용 IS NOT NULL)`

## 직원·프로젝트·평가의 관계

| 관계 | 실제 조인과 의미 |
| --- | --- |
| 직원 → 직원 서브타입·계정 | 네 서브타입과 `계정`은 각각 `직원번호`를 PK 겸 FK로 쓴다. 직원은 `직원구분`과 일치하는 서브타입 하나를 가져야 한다(B01). 계정은 FK상 0~1개이고, 등록 프로시저는 계정까지 만든다. |
| 개발자 → 기술·경력 | `개발자.직원번호`로 `보유기술`과 `외부경력`을 조회한다. `보유기술.기술번호`와 `프로젝트요구기술.기술번호`는 동일한 `기술` 기준정보를 참조한다. `숙련도`는 상·중·하, `기술등급`과 `최소기술등급`은 초급·중급·고급·특급이다. |
| 프로젝트 → 발주처·직무별 계획 | `프로젝트.발주처번호`는 NULL일 수 있고, 시드에서 NULL은 자체 프로젝트다. `프로젝트인력계획`은 `프로젝트번호`와 `직무번호`에 연결되며 필요 인원·비율·기간을 저장한다. `투입요청`과 계획 사이의 직접 FK는 없다. |
| 요청 → PM·경영관리직원 | `투입요청.요청자직원번호`는 개발자, `처리자직원번호`는 경영관리직원을 참조한다. PM 자격은 해당 프로젝트의 `프로젝트투입`과 `직무.직무명='PM'`으로 확인한다. |
| 개발자 ↔ 프로젝트 | 교차 테이블 `프로젝트투입`이 개발자, 프로젝트, 직무, 기간, 비율을 연결한다. `프로젝트투입.요청번호`는 하나의 요청에 연결되는 선택 FK이며, 업무규칙상 일반 직무에는 필수다. |
| 개발자 → 프로젝트평가 → 평가회차 | `프로젝트평가.피평가자직원번호`는 개발자, `프로젝트번호`와 `회차번호`는 각각 프로젝트와 평가회차를 참조한다. 평가 대상은 해당 프로젝트의 투입 이력이 있고, 평가일은 정상 종료일 이후이면서 회차 기간 안이어야 한다(B18). |
| 프로젝트평가 → 평가자·항목 | 4개 평가 서브타입은 `평가번호`를 공유한다. `고객평가`는 의뢰를, `PM평가`·`동료평가`는 평가자의 투입을 참조한다. `자기평가`의 평가자는 부모의 피평가자다. `평가항목결과`는 `평가번호`와 `평가항목번호`별로 한 행을 저장한다. |
| 고객평가의뢰 → 프로젝트·고객사·PM | 정상 종료한 외부 프로젝트의 발주처와 고객사담당자의 발주처가 같아야 한다. `"담당PM투입번호"`는 동일 프로젝트의 PM 투입을 참조한다. 고객평가는 해당 프로젝트에 대한 의뢰의 회신일자가 있을 때 연결할 수 있다(B15·B20). |

시드와 진단 SQL에서 사용하는 PM/PL 고급·특급 조건, 고급·특급의 외부경력 보유, 날짜별 PM 공백 0건은 별도 점검 항목이다. 신규 배정에 적용할 등급·경력 기준은 추천 정책에서 명시해야 한다. DB 업무규칙은 PM의 기간 중복을 차단하고, PM이 없는 날짜의 존재는 07·08에서 진단한다. [업무규칙 DDL](../database/schema/03_DDL_업무규칙_구현.sql) · [07 추가 검증](../database/validation/07_현실성_및_정합성_추가검증.sql) · [08 PM 공백 조회](../database/validation/08_최종_설치상태_및_PM_공백_조회.sql)

## PL/SQL 패키지와 트리거

### 패키지 공개 인터페이스

`DBP_BR`은 `AUTHID DEFINER` 패키지다. 향후 FastAPI는 `python-oracledb`의 `cursor.callproc`로 스키마가 소유한 프로시저에 IN 인자를 바인딩하거나 `BEGIN … END;` 바인드 블록을 사용한다. 패키지 명세의 인자 순서를 따르고 Oracle `DATE`에는 날짜 값을 바인딩한다. 쓰기 프로시저는 호출자 트랜잭션에 참여한다. 성공 시 호출자가 커밋하고 실패 시 롤백한다. 트리거는 지정 테이블의 DML에 따라 자동 실행된다. [패키지 명세](../database/schema/03_DDL_업무규칙_구현.sql#L34)

승인 호출 형태는 `cursor.callproc("DBP_BR.approve_request", [manager_id, request_id, approved_count, approved_rate])`다. 별도의 실행 계정으로 접속하면 DBA가 승인한 스키마 한정 이름과 패키지 실행 권한을 사용한다. [승인 구현](../database/schema/03_DDL_업무규칙_구현.sql#L691)

| 공개 프로시저와 시그니처 | 역할 |
| --- | --- |
| `register_employee(p_id IN VARCHAR2, p_name IN VARCHAR2, p_cipher IN VARCHAR2, p_rrn_hash IN VARCHAR2, p_education IN VARCHAR2, p_hire_date IN DATE, p_type IN VARCHAR2, p_child_value IN VARCHAR2, p_login IN VARCHAR2, p_password_hash IN VARCHAR2, p_email IN VARCHAR2 DEFAULT NULL)` | 직원·일치하는 서브타입·계정 원자 등록. `p_id`에 NULL을 넘기면 채번한다. `p_child_value`는 유형별 `기술등급`·`담당영역`·`직책`·`연구분야`다. 채번된 번호에 대한 OUT 인자는 없다. 계정 권한은 기본값을 사용한다. |
| `retire_employee(p_id IN VARCHAR2, p_retire_date IN DATE)` / `leave_employee(p_id IN VARCHAR2, p_leave_date IN DATE)` | 퇴사·휴직일 이후 미래 배정을 제거하고 해당일까지 진행 배정을 마감한다. 필요한 완료 요청을 충원중으로 복귀시키고 재직상태를 갱신한다. |
| `delete_unstarted_project(p_project IN VARCHAR2)` | DB 날짜 기준 미착수 프로젝트의 관련 요청·투입·계획·요구기술을 순서대로 제거한다. 평가·고객평가 의뢰·이미 시작된 투입이 있으면 거부한다. |
| `close_project(p_project IN VARCHAR2, p_end_date IN DATE, p_cancel IN CHAR DEFAULT 'N')` | 미래 배정을 제거하고 진행 배정을 마감한 뒤 정상 종료(`N`) 또는 취소(`Y`)로 처리한다. |
| `approve_request(p_manager IN VARCHAR2, p_request IN NUMBER, p_count IN NUMBER, p_rate IN NUMBER)` | 재직 중인 경영관리직원과 요청 상태·승인값을 검사하고 `충원중`으로 변경한다. 승인자·처리일시·의견도 기록한다. |
| `complete_request(p_manager IN VARCHAR2, p_request IN NUMBER)` | 재직 경영관리직원의 명시적 완료 경로. 이미 완료됐으면 반환하며, `충원중`일 때 시도한 완료는 B14를 통과해야 한다. 기존 승인 처리자는 유지된다. |
| `auto_complete_requests` | 모든 `충원중` 요청 중 연결된 투입 행 수가 승인 인원과 같은 요청을 완료한다. 정상 배정은 `DBP_TR_ASSIGN`의 문장 단계 호출을 이용한다. |
| `finalize_round(p_round IN NUMBER)` | 회차 행을 잠그고 가중치 4종·합계 100, 평가 존재, 서브타입 및 항목 완전성을 검사한 뒤 확정 여부와 시간을 기록한다. |
| `login_eligible(p_employee IN VARCHAR2)` | 직원과 계정을 조회해 비재직 또는 로그인 실패 5회 이상을 거부한다. 비밀번호 비교와 세션 발급은 호출 측 책임이다. |

그 밖의 공개 루틴은 진단과 트리거 내부에서 쓰인다. [패키지 본문](../database/schema/03_DDL_업무규칙_구현.sql#L76)

| 공개 루틴 | 역할 |
| --- | --- |
| `is_registering RETURN BOOLEAN`, `is_lifecycle RETURN BOOLEAN` | 세션별 내부 등록·종료 절차 상태를 읽는 함수다. |
| `check_subtypes`, `check_staff`, `check_projects`, `check_requests`, `check_assignments` | 직원 서브타입, 입·퇴사와 경력·투입, 프로젝트 기간, 요청자·승인·인원, 투입률·직무 규칙을 조회해 위반 시 오류를 발생시킨다. |
| `check_customer`, `check_rounds`, `check_weights`, `check_eval_base`, `check_eval_child`, `check_eval_complete` | 고객 의뢰 관계, 회차 기간/확정 상태, 가중치, 평가 대상/시점, 서브타입/중복, 평가 데이터 완전성을 검증한다. |
| `check_all`, `check_finish(p_round IN NUMBER)` | 전체 규칙을 점검하거나 지정 회차가 확정 가능한지 검사한다. |
| `subtype_is(p_employee IN VARCHAR2, p_type IN VARCHAR2)`, `eval_is(p_eval IN NUMBER, p_type IN VARCHAR2)` | 직원 및 평가의 부모 타입을 확인한다. `eval_is`는 회차 편집 가능 여부도 확인한다. |
| `eval_editable(p_eval IN NUMBER)`, `round_editable(p_round IN NUMBER)` | 평가의 회차를 찾거나 해당 회차를 `FOR UPDATE`로 잠근 후 확정 회차의 변경을 거부한다. |

### 최종 트리거 22개

| 트리거 | 대상과 자동 처리 |
| --- | --- |
| `DBP_TR_EMP` | `직원`. 행 단계에서 최초 채번 및 직원번호·구분 변경을 검사하고 문장 단계에서 서브타입과 재직 이력을 점검한다. 채번은 `DBP_EMP_NO_SEQ`의 전역 3자리 순번과 입사연도를 사용하며 시퀀스 최댓값은 999다. |
| `DBP_TR_DEV`, `DBP_TR_MARKETING`, `DBP_TR_MANAGEMENT`, `DBP_TR_RESEARCH` | 각각 개발자·마케팅직원·경영관리직원·연구개발직원. 직접 삭제와 식별자 변경을 거부하고 직원구분을 대조한다. |
| `DBP_TR_CAREER` | `외부경력`. 입사 전 외부경력 종료 및 직원·투입 정합성을 문장 후 검사한다. |
| `DBP_TR_JOB` | `직무`. 투입·요청·계획에서 참조하는 직무의 변경·삭제를 차단한다. |
| `DBP_TR_PROJECT` | `프로젝트`. 최초 종료예정일 설정·보존, 최초 종료 전환과 삭제 경로를 통제하고 관련 기간·고객 의뢰·평가를 검사한다. |
| `DBP_TR_PLAN` | `프로젝트인력계획`. 프로젝트 기간 범위를 검사한다. |
| `DBP_TR_ASSIGN` | `프로젝트투입`. 행 단계에서 프로젝트 → 직원 → 요청 부모 행을 잠그고 신규 투입 자격을 검사한다. 문장 단계에서 충원 자동 완료, 투입·요청 무결성 및 고객 의뢰·평가 정합성을 검사한다. |
| `DBP_TR_REQUEST` | `투입요청`. 프로젝트를 잠그고 신규 요청 상태·프로젝트 상태, 요청번호 불변, 상태 전이와 PM 자격·승인 배정을 검증한다. |
| `DBP_TR_CUSTOMER_CONTACT`, `DBP_TR_CUSTOMER_REQ` | 각각 `고객사담당자`, `고객평가의뢰`. 고객·프로젝트·PM·회신 관계를 검사한다. |
| `DBP_TR_ROUND` | `평가회차`. 기존 확정 회차의 UPDATE를 막고 `N → Y` 전환 조건과 회차 기간·평가 정합성을 검증한다. |
| `DBP_TR_WEIGHTS` | `평가유형가중치`. 확정 회차 및 평가가 등록된 회차의 가중치 수정에 제한을 두고, 평가가 존재하는 회차의 4종·100 합계를 검사한다. |
| `DBP_TR_EVAL` | `프로젝트평가`. 프로젝트와 회차를 잠그고 확정 회차 쓰기, 평가 시점·대상·유형 정합성을 검사한다. |
| `DBP_TR_CUSTOMER_EVAL`, `DBP_TR_PM_EVAL`, `DBP_TR_PEER_EVAL`, `DBP_TR_SELF_EVAL` | 각각 고객·PM·동료·자기 평가 서브타입. 부모 유형, 회차 편집 가능 여부, 평가자 자격 및 중복을 검증한다. 부모 생성 직후 자식이 없는 중간 상태는 허용하되 확정 시 완전성을 검사한다. |
| `DBP_TR_RESULT` | `평가항목결과`. 확정 회차 결과의 추가·수정·삭제를 막는다. |
| `DBP_TR_CRITERIA` | `평가항목`. 확정 회차가 하나라도 있으면 항목 변경을 막는다. |

위반은 일반 제약조건 오류 또는 패키지의 `RAISE_APPLICATION_ERROR`로 전달된다. 예를 들어 B09 동시 투입률 초과는 `-20509`, B13 승인 인원 초과는 `-20513`, B14 완료 인원 불일치는 `-20514`, 확정 회차 변경은 `-20525`다. 일부 사용자 오류 코드는 여러 상황에서 재사용되므로 API는 작업 문맥으로 분류하고 응답에 원문 Oracle 오류를 노출하지 않는다. [업무규칙·트리거 소스](../database/schema/03_DDL_업무규칙_구현.sql#L769) · [06 업무규칙 테스트](../database/validation/06_업무규칙_테스트.sql)
