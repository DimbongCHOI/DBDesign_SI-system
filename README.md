# DBDesign_SI-system

명지대학교 데이터베이스설계 팀 프로젝트: **SI 업체 인력·프로젝트·평가 관리 시스템**.

## 기술 스택
- Frontend: React + TypeScript + Vite
- Backend: Python + FastAPI
- DBMS: Oracle Free 26ai (기존 구축 DB를 재사용)
- Oracle 드라이버: python-oracledb (기본 Thin 모드)

## 공식 데모 시나리오 (2개)

1. 인력 충원 요청 → 경영진 승인 → 인력 추천 → 배정 → 자동 충원완료
2. 평가회차별 종합점수 산정 (URQ010) 및 인덱스·Materialized View 성능 비교

충원 업무와 평가회차별 종합점수 조회를 구현했다. 두 기능은 시연 전용 스키마와 역할별 토큰을 사용한다. 인덱스·Materialized View 측정은 Phase 4에서 진행한다. [시연 DB 준비](docs/DEMO_DATABASE_SETUP.md) · [충원 API](docs/PHASE2_API_SPEC.md) · [평가 API와 산식](docs/PHASE3_EVALUATION_SPEC.md)

## 빠른 시작 (Windows PowerShell)

먼저 Git, Python 3.11 이상, Node.js 22.12 이상 및 Oracle 연결 환경을 준비합니다.

### 1. 클론
```powershell
git clone https://github.com/DimbongCHOI/DBDesign_SI-system.git
cd DBDesign_SI-system
```

### 2. FastAPI 실행

저장소 루트에서 `backend`로 이동한 뒤 기본 설정 파일을 준비한다. 기존 `.env`는 그대로 사용한다.

```powershell
cd backend
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
notepad .env
```

`ORACLE_USER`, `ORACLE_PASSWORD`, `ORACLE_DSN`에 담당자가 확인한 값을 입력한다. Easy Connect DSN은 `host:port/service_name` 형식이다. Oracle이 설치된 Windows에서 `lsnrctl services`로 리스너에 등록된 서비스명을 확인할 수 있다. 이미 승인된 접속 계정을 사용하고 로컬 `.env`와 비밀번호를 Git에 추가하지 않는다. [python-oracledb 연결 문서](https://python-oracledb.readthedocs.io/en/stable/user_guide/connection_handling.html)

설정을 저장한 뒤 같은 경로에서 실행한다.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

- `GET /api/health`는 FastAPI 실행 상태를 확인한다.
- `GET /api/health/database`는 `SELECT 1 FROM DUAL` 결과를 확인한다. HTTP 503이면 서버 로그에서 미설정 항목이나 Oracle 오류 분류와 코드를 확인한다.
- API 문서는 로컬 서버의 `/docs`에서 볼 수 있다.

### Oracle 스키마 읽기 전용 진단

같은 `backend` 경로에서 실행한다.

```powershell
.\.venv\Scripts\python.exe -m app.oracle_diagnostics
$LASTEXITCODE
```

기본 대상은 접속 세션의 현재 스키마다. 업무 스키마와 접속 계정이 다르면 확인할 소유자를 `--schema DBPROJECT` 형태로 지정한다. 진단은 현재 접속 사용자와 스키마, 업무 테이블 27개, 주요 데이터 7종의 건수, `DBP_BR` 명세·본문, 트리거 22개의 유효·활성 상태, 시연에 필요한 테이블 15개의 SELECT 가능 여부를 출력한다. 종료 코드는 정상 `0`, 접속·진단 실행 실패 `1`, 누락·유효성·권한 확인 항목 `2`다.

별도 계정의 카탈로그에서 보이지 않는 객체는 미확인으로 표시한다. 예를 들어 `ORA-00942`는 테이블 누락과 권한 부족 양쪽에서 발생할 수 있으므로 테이블이 카탈로그에 보이는지도 함께 확인한다. [Oracle 객체 카탈로그](https://docs.oracle.com/en/database/oracle/oracle-database/26/refrn/ALL_OBJECTS.html) · [트리거 카탈로그](https://docs.oracle.com/en/database/oracle/oracle-database/26/refrn/ALL_TRIGGERS.html) · [ORA-00942](https://docs.oracle.com/en/error-help/db/ora-00942/)

### 3. React 실행 (새 VS Code 터미널)
```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```
- 웹 화면: http://localhost:5173
- API 서버가 실행 중이면 웹에서 연결 상태가 '연결됨'으로 표시됩니다.
- 인력 충원 업무는 시연 계정과 연결 설정을 완료한 뒤 PM 및 경영관리직원 토큰으로 실행합니다. [시연 설정](docs/DEMO_DATABASE_SETUP.md)
- **특정 시점 투입 현황**에서 경영관리직원 토큰으로 로그인하여 기준일과 프로젝트명으로 실제 투입 기록을 조회합니다. [URQ005 명세](docs/URQ005_ASSIGNMENT_SPEC.md)
- **회차별 종합점수**에서 경영관리직원 토큰으로 로그인한 뒤 연도와 회차를 선택합니다. 유형별 가중치, 직원 점수 및 계산 근거를 조회할 수 있습니다. 미확정 회차는 참고용으로 표시합니다. [평가 검증 방법](docs/PHASE3_EVALUATION_SPEC.md#검증-및-재실행)

### 4. 백엔드 테스트
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

프런트엔드는 `frontend`에서 `npm.cmd run build`로 검증한다.

## 폴더 구조
```text
backend/      FastAPI, Oracle 연결 모듈, 테스트
frontend/     React + TypeScript 웹 화면
database/     구축 SQL을 검토한 뒤 추가할 영역 (원본 자료 자동 업로드 금지)
docs/         구현 계획 및 팀 개발 규칙
performance/  성능 비교 실험 자료
AGENTS.md     Codex 작업 규칙
```

## 중요 원칙
- 실제 구축 시점 **27개 테이블·38개 FK의 DDL/PLSQL이 최우선**입니다. 설계 단계 PDF의 과거 25개 테이블 ERD는 구현 기준이 아닙니다.
- 원본 구축 DB를 삭제하거나 초기화하지 않습니다. 개발·시연용 별도 스키마를 권장합니다.
- 개인정보 포함 자료, 비밀번호, 환경변수는 저장소에 커밋하지 않습니다.
- 팀 작업은 기능 브랜치와 Pull Request를 사용합니다.

세부 단계는 `docs/IMPLEMENTATION_PLAN.md`, Codex 지침은 `AGENTS.md`에서 확인하세요.
