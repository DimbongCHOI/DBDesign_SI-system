# DBDesign_SI-system

명지대학교 데이터베이스설계 팀 프로젝트: **SI 업체 인력·프로젝트·평가 관리 시스템**.

## 기술 스택
- Frontend: React + TypeScript + Vite
- Backend: Python + FastAPI
- DBMS: Oracle Free 26ai (기존 구축 DB를 재사용)
- Oracle 드라이버: python-oracledb (기본 Thin 모드)

## 공식 데모 시나리오 (2개)
1. 특정 기준일의 프로젝트 투입 현황 조회 (URQ005)
2. 평가회차별 종합점수 산정 (URQ010)

추가 과제: 인덱스 및 Materialized View 적용 전후 성능 비교. 현재 커밋은 **개발환경 스캐폴드**이며 데모 기능과 성능 실험은 아직 구현되지 않았습니다.

## 빠른 시작 (Windows PowerShell)

먼저 Git, Python 3.11 이상, Node.js 22.12 이상 및 Oracle 연결 환경을 준비합니다.

### 1. 클론
```powershell
git clone https://github.com/DimbongCHOI/DBDesign_SI-system.git
cd DBDesign_SI-system
```

### 2. FastAPI 실행
```powershell
cd backend
Copy-Item .env.example .env
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```
- 백엔드 상태: http://127.0.0.1:8000/api/health
- Oracle 접속 상태: http://127.0.0.1:8000/api/health/database
- API 문서: http://127.0.0.1:8000/docs
- Oracle 연결을 확인하려면 `backend/.env`의 `ORACLE_USER`, `ORACLE_PASSWORD`, `ORACLE_DSN`을 실제 로컬 접속 값으로 바꾸세요. **.env는 Git에 올리지 마세요.**
- Oracle 미연결이어도 FastAPI 자체는 실행됩니다. DB 상태 API는 503을 반환합니다.

### 3. React 실행 (새 VS Code 터미널)
```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```
- 웹 화면: http://localhost:5173
- API 서버가 실행 중이면 웹에서 연결 상태가 '연결됨'으로 표시됩니다.

### 4. 백엔드 테스트
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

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
- 공식 데모는 2개이며, 충원 승인·인력 배정은 선택적 확장 기능입니다.
- 팀 작업은 기능 브랜치와 Pull Request를 사용합니다.

세부 단계는 `docs/IMPLEMENTATION_PLAN.md`, Codex 지침은 `AGENTS.md`에서 확인하세요.
