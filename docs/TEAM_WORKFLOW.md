# GitHub 협업 규칙

- 기본 브랜치: `main` (데모 가능한 안정 버전)
- 작업 브랜치: `feat/assignment-query`, `feat/evaluation-score`, `perf/index-experiment`, `docs/report` 등
- 팀원은 자기 브랜치에서 커밋 후 Pull Request를 생성하고 리뷰를 거쳐 `main`에 병합합니다.
- 변경이 DB 동작에 영향을 미치는 PR은 실행 전 SQL, 예상 영향, 되돌리는 방법과 테스트 증거를 포함합니다.
- 원본 DDL/DML과 DBPROJECT의 테스트 데이터를 직접 수정하지 않습니다.
- 의존성과 생성물: `backend/.venv`, `frontend/node_modules`, `frontend/dist`는 Git에 올리지 않습니다.
- `.env`나 개인식별정보가 실수로 커밋되면 즉시 공유/노출 중단 후 키 변경 및 기록 정리 절차를 진행합니다.
- 담당과 실제 완료 여부는 PR/Issue로 추적하고, README의 '예정'을 검증 없이 '완료'로 바꾸지 않습니다.
