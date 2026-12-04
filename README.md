# SI 인력·프로젝트 관리 시스템

명지대학교 컴퓨터공학과 데이터베이스설계 1조 프로젝트다. SI 프로젝트의 인력 수요, 실제 투입, 평가를 하나의 데이터베이스에 연결해 충원 상태와 평가 근거를 추적한다.

**팀원** 최규찬 · 강민채 · 배연진 · 최가율

기본 업무 데이터는 Problem Description과 요구사항 정의서의 SI 기업 규모를 반영한다. 직원은 100명이며 개발자 70명과 마케팅·경영관리·연구개발 직원 30명으로 구성된다. 월평균 약 10개 프로젝트의 업무량을 모델링하고, 성능 비교에는 별도의 170명·500명 합성 데이터셋을 사용했다. [기본 데이터와 확대 규모](docs/DATABASE.md#기본-업무-데이터와-실험-데이터)

## 주요 기능

| 기능 | 동작 |
| --- | --- |
| 공식 시연 1 · 인력 충원 | PM이 요청하면 경영관리직원이 인원·투입률을 승인한다. 시스템은 기술과 가용 투입률에 따른 개발자 후보를 보여준다. 승인 인원을 채우면 Oracle 트리거가 자동으로 `충원완료` 처리한다. |
| 공식 시연 2 · 회차별 종합점수 | Oracle에서 평가번호별 평균과 직원·유형별 평균을 집계하고 회차의 저장 가중치를 적용한다. 누락 유형은 유효 가중치에서 제외한다. 화면에서 산식과 미수신 사유를 확인할 수 있다. |
| 특정 시점 투입 현황 · URQ005 | 선택한 날짜에 투입 기간이 겹치는 프로젝트·직원·직무·투입률을 조회한다. |
| 성능 개선 결과 | 격리 스키마에서 측정한 세 가지 Baseline/Index/MV 실험과 SQL 재작성 A~F 실험을 정적 보고서로 표시한다. |

[역할별 시연 절차](docs/USER_GUIDE.md) · [요청 권한과 평가 산식](docs/ARCHITECTURE.md)

## 시스템과 데이터베이스

React·TypeScript·Vite 화면은 FastAPI의 `/api`를 호출한다. Python 3.11 이상과 `python-oracledb` Thin 연결을 통해 Oracle Free 26ai에서 업무를 처리한다. 성능 페이지는 검증 후 게시된 JSON과 실행계획 TXT를 정적으로 읽는다. [전체 아키텍처](docs/ARCHITECTURE.md)

최종 구축 DDL은 **27개 테이블, 38개 FK**를 정의한다. 직원과 평가를 각각 기본 엔터티와 서브타입으로 나누고, 보유기술·요구기술은 연결 테이블에, 회차·유형 가중치와 평가항목 결과는 각 집계 단위에 저장한다. PK·FK·UNIQUE·CHECK로 선언적 제약을 적용하고, 여러 행·테이블에 걸친 **B01~B30**은 `DBP_BR`과 최종 트리거 22개로 관리한다. 동시 투입률 100% 초과(B09)와 잘못된 충원완료(B14)가 대표 사례다. 원본, 실제 시연, 성능 실험, 복구 검증은 하나의 Oracle 데이터베이스 안에서 목적별 스키마로 격리했다. [DB 구축 순서와 관계형 스키마](docs/DATABASE.md) · [B01~B30 검증](docs/VALIDATION.md)

동일 요청의 동일 개발자 재배정은 FastAPI와 Oracle이 함께 차단한다. 함수 기반 고유 인덱스 `UQ_ASSIGN_REQ_EMP`의 직접 INSERT 차단과 정상 충원 흐름을 격리 스키마에서 검증한 뒤, 2026년 12월 4일 `DBPROJECT`와 `DBPROJECT_DEMO`에 적용했다. 두 스키마 모두 27개 테이블의 적용 전후 데이터 지문이 일치했고 B01~B30 위반은 0건이었다. [적용 및 재현 검증](docs/VALIDATION.md#동일-요청의-중복-배정)

## 성능 최적화 결과

| Baseline/Index/MV 실험 | Baseline 중앙값(ms) | Index 중앙값(ms) | MV 중앙값(ms) |
| --- | ---: | ---: | ---: |
| 중규모 전체 직원 | 13.827 | 11.912 | 4.145 |
| 대규모 전체 직원 | 87.550 | 91.422 | 18.803 |
| 대규모 직원 1명 | 28.920 | 28.237 | 7.056 |

세 실험은 기존 SQL에서 후보 인덱스를 사용하지 않았고, 명시적 MV 접근과 결과 동일성·갱신·원복을 검증했다. 별도 SQL 재작성 실험에서는 D와 F가 힌트 없이 후보 인덱스를 사용했다. A → D 기준 중앙값은 **26.117 → 1.115ms(95.7% 감소)**, Buffers는 **765 → 43(94.4% 감소)**다. MV 비교와 재작성 비교는 각각의 실험 조건 안에서 해석한다. [네 실험의 원본·실행계획·재현 절차](performance/README.md)

## 실행 방법

Windows PowerShell 기준이다. Git, Python 3.11 이상, Node.js 22.12 이상과 승인된 Oracle 서비스가 필요하다. 먼저 저장소를 복제하고 루트에서 시작한다.

```powershell
git clone https://github.com/DimbongCHOI/DBDesign_SI-system.git
Set-Location DBDesign_SI-system
Set-Location backend
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

[`backend/.env.example`](backend/.env.example)을 기준으로 로컬 `backend/.env`에 `ORACLE_*` 기본 진단 연결과 `DEMO_ORACLE_*` 시연 연결을 채운다. DSN은 `host:port/service_name` 형식이다. 역할별 토큰과 직원번호, 승인된 PDB 및 계정 준비 절차는 시연 가이드를 따른다. 기본 쓰기 플래그는 `false`다. [시연 환경변수와 원복](docs/USER_GUIDE.md)

```powershell
$env:DEMO_ALLOW_WRITES = 'false'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

별도 터미널을 저장소 루트에서 연다.

```powershell
Set-Location frontend
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

[시연 가이드](http://127.0.0.1:5173/#/demo) · [성능 개선 결과](http://127.0.0.1:5173/#/system/performance) · [FastAPI 문서](http://127.0.0.1:8000/docs). 성능 비교 화면은 게시 파일만으로 열 수 있다.

새 DB는 DBA가 승인한 **빈 격리 스키마**에서 `01 DDL → 02 합성 시드 → 03 패키지·트리거 → 04 읽기 검증` 순서로 준비한다. 01이 고유 인덱스를 생성한다. 기존 DB용 마이그레이션은 01의 이전 버전으로 구축한 환경 중 그 인덱스가 없는 경우에만 사용한다. [구축 절차](docs/DATABASE.md#구축-순서) · [검증 명령](docs/VALIDATION.md#로컬-검증-명령)

## 저장소 구성

| 경로 | 내용 |
| --- | --- |
| [backend/](backend/) | FastAPI 업무 API, Oracle 연결, 회귀 테스트 |
| [frontend/](frontend/) | React 화면과 게시용 성능 자료 |
| [database/](database/) | 구축·합성 시드·제약 검증·시연 설치·고유성 마이그레이션 SQL |
| [docs/](docs/) | DB, 아키텍처, 시연, 검증 문서 |
| [performance/](performance/) | 실험 CLI, SQL, 원본 측정 자료와 재게시 스크립트 |

팀 변경은 브랜치와 PR로 검토하고 DB 영향, 검증 결과, 복구 방법을 함께 기록한다. 자격증명, 원본 개인정보, Oracle 복구 덤프는 로컬에 보관한다. [PR 검토 항목](.github/pull_request_template.md) · [작업 지침](AGENTS.md)
