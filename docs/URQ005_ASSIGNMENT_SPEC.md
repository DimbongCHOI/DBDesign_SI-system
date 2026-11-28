# URQ005 · 특정 시점 프로젝트 투입 현황

## 범위

경영관리직원이 기준일과 선택적인 프로젝트명 일부를 입력하면 해당 날짜에 투입 중이었던 직원의 **프로젝트투입 기록**을 조회한다. 사내 직원·프로젝트의 **현재** 재직·진행 상태는 과거 기록을 삭제하지 않으며 이력을 조회할 수 있도록 결과에 필터로 적용하지 않는다.

- Endpoint: `GET /api/assignments?reference_date=2026-09-16&project_name=민원`
- 인증: 기존 DEMO_MANAGER_TOKEN Bearer, 재직 경영관리직원 검증. 인증 누락 401, PM/권한 없음 403, 잘못된 날짜/검색어 422, DB 오류 503.
- 응답: `reference_date`, `project_name`, `count`, `rows` (투입번호, 프로젝트·직원 ID/이름, 직무명, 투입률, 기간).
- SQL: 기존 `DBPROJECT_DEMO.프로젝트투입`, `프로젝트`, `직원`, `직무` 네 테이블 INNER JOIN. 바인드 변수로 날짜 및 부분 검색어 처리.
- 기준일 포괄: 투입시작일이 기준일의 다음날 00:00보다 이전, 투입종료일이 NULL이거나 기준일 00:00 이상이면 포함. Oracle DATE 시간 성분이 있어도 기준일 양 끝을 포함한다. 프로젝트명 조건은 대소문자 무관한 **문자 그대로의 부분 검색**으로 `INSTR` 사용.
- 동일 직원이 복수 프로젝트 또는 서로 다른 투입기간에 참여했다면 각 `투입번호`를 별도 행으로 출력한다. 임의로 중복 제거하지 않는다.
- 보안: 읽기 전용 `demo_cursor(write=False)`, 세션 사용자·스키마 검증, no-store 헤더, 개인정보와 서술란을 응답하지 않는다. `DBPROJECT` 원본에 접근하거나 DDL/DML을 수행하지 않는다.

## 구현 파일

- `backend/app/assignments/{router,repository,schemas}.py` 및 `backend/app/main.py`
- `frontend/src/assignments/AssignmentsPage.tsx` 및 `frontend/src/App.tsx`
- `backend/tests/test_assignments.py`

## 로컬 실행 및 수동 검증

1. 기존 `backend/.env`에서 DEMO 설정을 점검하고 FastAPI를 실행한다. 읽기 전용 조회이므로 `DEMO_ALLOW_WRITES=false`여도 동작한다.
2. `frontend`에서 `npm.cmd run dev` 실행 후 `http://localhost:5173/#/projects/assignments` 접속.
3. `DEMO_MANAGER_TOKEN`의 값만 입력해 로그인한다. `Bearer ` 접두어를 입력하거나 토큰을 채팅·캡처에 노출하지 않는다.
4. 2026-09-16을 선택해 전체 조회한 뒤 프로젝트명 일부를 입력하여 필터 결과와 건수를 확인한다.
5. SQL Developer에서 같은 시연 스키마·날짜로 별도 SELECT를 수행하여 투입번호와 기간, 직무, 인원 수를 대조한다.
6. 빈 결과 날짜, PM 토큰 403, 인증 누락 401, 날짜 오류 422, 원본 DB 스키마 연결 503을 검사한다.

자동 테스트: `cd backend; .\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider`.
프론트 빌드: `cd frontend; npm.cmd run build`.

이 기능은 공식 데모 2개와 별개인 기존 요구사항이다. 실제 Oracle 조회 결과와 빌드 검증은 기능 브랜치를 로컬에 반영한 뒤 별도 기록한다.
