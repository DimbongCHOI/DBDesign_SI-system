# 인력 충원 시연 API

React는 FastAPI `/api`를 호출한다. 충원 API의 SELECT와 쓰기는 시연 전용 Thin 연결을 사용한다. 기존 두 Health API는 원본 연결의 상태 확인 용도로 사용한다. [시연 접속과 초기화](DEMO_DATABASE_SETUP.md)

## 인증과 권한

- 시연 토큰을 `Authorization: Bearer <토큰>` 헤더로 보내면 서버가 로컬 환경변수에 연결된 직원번호와 역할을 결정한다. 두 토큰의 설정이 모두 필요하다. 허용 형식은 알파벳·숫자·밑줄·하이픈 32~256자이며 토큰과 직원번호는 역할별로 달라야 한다.
- 요청마다 Oracle 직원의 재직상태와 개발자·경영관리직원 서브타입을 확인한다. 요청 등록 시 프로젝트의 현재 PM 투입을 다시 확인한다. PM은 본인 요청만 열람하며 경영관리직원은 승인·추천·배정을 처리한다.
- 시연 화면은 토큰을 메모리에 보관하고 화면 이탈·새로고침·로그아웃 시 지운다. 초기 시드의 가짜 비밀번호 해시를 인증에 사용하지 않는다. 로컬 시연용 고정 토큰 방식이며 운영 배포에는 만료·폐기·감사 정책과 정식 인증 제공자가 필요하다.
- 모든 충원 SELECT는 Oracle의 `SESSION_USER`와 `CURRENT_SCHEMA`가 둘 다 `DBPROJECT_DEMO`이고 프록시 사용자가 NULL일 때만 허용한다. POST는 추가로 `DEMO_ALLOW_WRITES=true`가 필요하다. 충원 SQL은 고정된 스키마 이름과 바인드 변수를 사용하며, 시연 연결에 실패하면 오류로 종료한다.

## 엔드포인트

| 메서드와 경로 | 역할 | 입력 및 결과 |
| --- | --- | --- |
| `GET /api/staffing/session` | PM·경영관리직원 | 인증된 `employee_id`, `role` (`pm` 또는 `manager`) |
| `GET /api/projects/active` | PM·경영관리직원 | 진행 프로젝트의 번호·이름·기간·현재 담당 PM. PM은 본인 담당만 조회 |
| `GET /api/staffing/jobs` | PM | `job_id`, `name`을 담은 직무 목록 |
| `GET /api/staffing-requests` | PM·경영관리직원 | 선택적으로 `?status=요청`. 프로젝트·직무·요청자·처리자 JOIN, 상태와 실배정 건수 |
| `GET /api/staffing-requests/{request_id}` | PM·경영관리직원 | 승인 조건·처리자·처리일시와 실제 배정 목록을 포함한 상세 |
| `POST /api/staffing-requests` | PM | 요청 생성 또는 동일 요청 조회. 반환값은 DB에서 읽은 상세 |
| `POST /api/staffing-requests/{request_id}/approve` | 경영관리직원 | 승인 인원·비율을 패키지에 전달하고 처리 후 상세 반환 |
| `GET /api/staffing-requests/{request_id}/candidates` | 경영관리직원 | 충원중 요청의 전체 승인 기간 기준 추천 결과 |
| `POST /api/staffing-requests/{request_id}/assign` | 경영관리직원 | 선택 직원의 기간을 검증해 배정하고 트리거 실행 후 상세 반환 |

성공은 HTTP 200이다. 401은 인증 실패, 403은 역할·열람 범위 거부, 404는 대상 없음, 409는 중복·동시성·업무 상태 충돌, 422는 요청값 검증 실패, 503은 시연 설정·접속 또는 DB 작업 오류다. Oracle 오류 원문과 접속값은 공개 응답에서 제외한다.

## 요청과 응답 예시

아래 ID와 수치는 API 사용 예시다. 실제 값은 선택한 프로젝트, 직무, Oracle 요청 상태에 따라 달라진다.

PM이 보내는 생성 입력에서 요청자 번호는 서버가 결정한다. 날짜는 `YYYY-MM-DD`로 보내며 Oracle DATE의 자정 값으로 바인딩한다. 진행 프로젝트의 착수일·예정 종료일 안에서 입력한다.

```json
{
  "project_id": "P2026021",
  "job_id": 3,
  "requested_count": 3,
  "requested_rate": 50,
  "start_date": "2026-11-28",
  "end_date": "2026-12-31",
  "reason": "분석 업무 지원"
}
```

승인 입력은 `{"approved_count":2,"approved_rate":20}`이다. 인원과 비율은 요청 이하이며 비율은 20·50·100 중 하나다. `DBP_BR.approve_request(직원번호, 요청번호, 승인인원, 승인투입률)`가 조정 여부, 승인자와 처리시각을 저장한다.

추천 결과에는 `employee_id`, `employee_name`, `grade`, `required_skills_met`, `preferred_skill_count`, `skills`, `minimum_remaining_rate`, `explanation`이 포함된다. 필수기술을 보유하고 그 기술의 프로젝트 최소 등급을 만족한 재직 개발자만 반환한다. 우대 충족 개수, 관련 숙련도 합(상 3·중 2·하 1), 관련 경험개월수 합, 최소 잔여율 순으로 내림차순 정렬하고 직원번호로 동점을 정리한다.

투입률은 기간 시작점과 겹치는 기존 투입의 시작·종료 이벤트를 검사한다. 양 끝을 포함하며 같은 시각에는 시작을 종료보다 먼저 센다. 종료일 NULL은 B09와 같은 상한일로 계산한다. 기존 최대 동시 투입률을 100에서 뺀 최저 잔여율이 승인 투입률 이상이어야 한다. GET은 승인 요청 전체 기간을 사용하고 POST는 제출한 배정기간을 잠금 후 다시 검사한다.

배정 입력에는 후보 직원번호와 기간만 보낸다.

```json
{
  "employee_id": "E2025021",
  "start_date": "2026-11-28",
  "end_date": "2026-12-31"
}
```

배정 후 상세 응답의 예시 일부는 다음과 같다. 단일 상세 SQL로 요청 상태와 배정내역을 같은 조회 시점에서 읽는다.

```json
{
  "request_id": 1000000,
  "status": "충원완료",
  "approved_count": 2,
  "approved_rate": 20,
  "approver_id": "E2025081",
  "approved_at": "2026-11-28T13:00:00",
  "approval_note": "일부 승인",
  "assigned_count": 2
}
```

## 상태 전이와 트랜잭션

1. `투입요청` INSERT 후 기본 상태 `요청`을 읽는다. 동일 PM의 프로젝트·직무·기간·인원·비율·정규화된 사유까지 같은 제출은 기존 요청을 반환한다.
2. 승인 패키지 실행 후 `충원중`과 저장된 승인 정보를 읽는다. 동일 승인자의 승인값을 재전송하면 저장된 결과를 반환한다.
3. 배정 INSERT에는 요청에서 읽은 프로젝트·직무·승인투입률을 사용한다. 투입 시작·종료일은 승인 요청 기간 안에 있어야 한다. 서버는 같은 요청에 이미 배정된 직원의 재배정을 거부한다.
4. `DBP_TR_ASSIGN`은 연결 투입 건수와 승인 인원을 비교해 해당 요청을 자동 완료한다. API는 승인 정보와 `충원중`·`충원완료`를 그대로 읽는다.

쓰기 시 프로젝트 → 직원(직원번호 순) → 요청 순서로 행을 잠근다. 저장 대상과 권한을 다시 확인하고 DB 상태를 읽은 뒤 요청 단위로 커밋한다. 오류는 롤백한다. 각 단계는 별도 HTTP 요청이므로 전체 데모를 되돌릴 때는 시연 스냅샷을 복원한다. 반려 상태의 조회를 지원하며 반려 처리 API는 후속 범위다. [시연 초기화](DEMO_DATABASE_SETUP.md)

## 검증

PowerShell에서 `backend`의 `.\.venv\Scripts\python.exe -m pytest`와 `frontend`의 `npm.cmd run build`를 실행한다. 모의 테스트는 인증·제약조건·중복·기간 중간 가용성·배정 부분/완료·롤백·원본 쓰기 차단을 검증한다. 시연 DB의 패키지 호출·트리거 자동 완료 및 동시 쓰기 검증에는 별도 시연 계정과 승인된 데이터가 필요하다.
