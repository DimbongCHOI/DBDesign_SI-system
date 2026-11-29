from datetime import date, datetime

import oracledb

from .schemas import (
    Actor, Approval, Assignment, AssignmentInput, CreateRequest, Job, Project, RequestDetail,
    RequestSummary, Status,
)

REQUEST_SELECT = """
    SELECT r.요청번호 AS request_id, r.프로젝트번호 AS project_id,
           p.프로젝트명 AS project_name, r.요청자직원번호 AS requester_id,
           e.직원명 AS requester_name, r.직무번호 AS job_id, j.직무명 AS job_name,
           r.필요인원 AS requested_count, r.요청투입률 AS requested_rate,
           r.요청시작일 AS start_date, r.요청종료일 AS end_date, r.요청사유 AS reason,
           r.요청상태 AS status, r.요청일시 AS requested_at, r.처리자직원번호 AS approver_id,
           m.직원명 AS approver_name, r.처리일시 AS approved_at, r.승인인원 AS approved_count,
           r.승인투입률 AS approved_rate, r.처리의견 AS approval_note,
           (SELECT COUNT(*) FROM DBPROJECT_DEMO.프로젝트투입 a
            WHERE a.요청번호 = r.요청번호) AS assigned_count
    FROM DBPROJECT_DEMO.투입요청 r
    JOIN DBPROJECT_DEMO.프로젝트 p ON p.프로젝트번호 = r.프로젝트번호
    JOIN DBPROJECT_DEMO.직원 e ON e.직원번호 = r.요청자직원번호
    JOIN DBPROJECT_DEMO.직무 j ON j.직무번호 = r.직무번호
    LEFT JOIN DBPROJECT_DEMO.직원 m ON m.직원번호 = r.처리자직원번호
"""

ACTIVE_PROJECT = """
    p.착수일자 <= SYSDATE AND p.종료예정일자 >= TRUNC(SYSDATE)
    AND p.종료일자 IS NULL AND p.중단상태 IS NULL
"""


class Repository:
    def __init__(self, cursor: oracledb.Cursor):
        self.cursor = cursor

    def actor_is_active(self, actor: Actor) -> bool:
        self.cursor.execute("""
            SELECT 1 FROM DBPROJECT_DEMO.직원 e
            WHERE e.직원번호 = :employee_id AND e.재직상태 = '재직'
              AND ((:role = 'pm' AND EXISTS (
                    SELECT 1 FROM DBPROJECT_DEMO.개발자 d WHERE d.직원번호 = e.직원번호))
                OR (:role = 'manager' AND EXISTS (
                    SELECT 1 FROM DBPROJECT_DEMO.경영관리직원 m WHERE m.직원번호 = e.직원번호)))
        """, employee_id=actor.employee_id, role=actor.role)
        return self.cursor.fetchone() is not None

    def projects(self, pm_id: str | None) -> list[Project]:
        self.cursor.execute(f"""
            SELECT p.프로젝트번호, p.프로젝트명, p.착수일자, p.종료예정일자, pm.직원번호, pm.직원명
            FROM DBPROJECT_DEMO.프로젝트 p
            LEFT JOIN (
                SELECT a.프로젝트번호, e.직원번호, e.직원명
                FROM DBPROJECT_DEMO.프로젝트투입 a
                JOIN DBPROJECT_DEMO.직무 j ON j.직무번호 = a.직무번호 AND j.직무명 = 'PM'
                JOIN DBPROJECT_DEMO.직원 e ON e.직원번호 = a.직원번호
                WHERE a.투입시작일 <= SYSDATE
                  AND NVL(a.투입종료일, DATE '9999-12-31') >= SYSDATE
            ) pm ON pm.프로젝트번호 = p.프로젝트번호
            WHERE {ACTIVE_PROJECT} AND (:pm_id IS NULL OR pm.직원번호 = :pm_id)
            ORDER BY p.프로젝트번호
        """, pm_id=pm_id)
        return [
            Project(project_id=key, name=name, start_date=start, end_date=end, pm_id=pm, pm_name=pm_name)
            for key, name, start, end, pm, pm_name in self.cursor
        ]

    def jobs(self) -> list[Job]:
        self.cursor.execute("SELECT 직무번호, 직무명 FROM DBPROJECT_DEMO.직무 ORDER BY 직무번호")
        return [Job(job_id=key, name=name) for key, name in self.cursor]

    def _request_rows(self, condition: str, **binds) -> list[RequestSummary]:
        # Callers supply fixed condition strings; all input values are bound.
        self.cursor.execute(REQUEST_SELECT + condition, **binds)
        names = [column[0].lower() for column in self.cursor.description]
        return [RequestSummary(**dict(zip(names, row, strict=True))) for row in self.cursor]

    def requests(self, requester_id: str | None, status: Status | None) -> list[RequestSummary]:
        return self._request_rows("""
            WHERE (:requester IS NULL OR r.요청자직원번호 = :requester)
              AND (:status IS NULL OR r.요청상태 = :status)
            ORDER BY r.요청일시 DESC, r.요청번호 DESC
        """, requester=requester_id, status=status)

    def request(self, request_id: int, requester_id: str | None = None) -> RequestDetail | None:
        self.cursor.execute(f"""
            WITH request_data AS (
                {REQUEST_SELECT}
                WHERE r.요청번호 = :request_id
                  AND (:requester IS NULL OR r.요청자직원번호 = :requester)
            )
            SELECT r.*, a.투입번호, a.직원번호, e.직원명, a.투입시작일, a.투입종료일, a.투입률
            FROM request_data r
            LEFT JOIN DBPROJECT_DEMO.프로젝트투입 a ON a.요청번호 = r.request_id
            LEFT JOIN DBPROJECT_DEMO.직원 e ON e.직원번호 = a.직원번호
            ORDER BY a.투입번호
        """, request_id=request_id, requester=requester_id)
        names = [column[0].lower() for column in self.cursor.description[:-6]]
        rows = self.cursor.fetchall()
        if not rows:
            return None
        assignments = []
        for row in rows:
            key, employee, name, start, end, rate = row[-6:]
            if key is not None:
                assignments.append(Assignment(
                    assignment_id=key, employee_id=employee, employee_name=name,
                    start_date=start, end_date=end, rate=rate,
                ))
        return RequestDetail(**dict(zip(names, rows[0][:-6], strict=True)), assignments=assignments)

    def request_project(self, request_id: int) -> str | None:
        self.cursor.execute("""
            SELECT 프로젝트번호 FROM DBPROJECT_DEMO.투입요청 WHERE 요청번호 = :request_id
        """, request_id=request_id)
        row = self.cursor.fetchone()
        return row[0] if row else None

    def lock_project(self, project_id: str) -> bool:
        self.cursor.execute("""
            SELECT 프로젝트번호 FROM DBPROJECT_DEMO.프로젝트
            WHERE 프로젝트번호 = :project_id FOR UPDATE WAIT 5
        """, project_id=project_id)
        return self.cursor.fetchone() is not None

    def lock_employees(self, first: str, second: str | None = None) -> None:
        self.cursor.execute("""
            SELECT 직원번호 FROM DBPROJECT_DEMO.직원
            WHERE 직원번호 IN (:first_id, :second_id) ORDER BY 직원번호 FOR UPDATE WAIT 5
        """, first_id=first, second_id=second)
        self.cursor.fetchall()

    def lock_request(self, request_id: int, project_id: str) -> bool:
        self.cursor.execute("""
            SELECT 요청번호 FROM DBPROJECT_DEMO.투입요청
            WHERE 요청번호 = :request_id AND 프로젝트번호 = :project_id FOR UPDATE WAIT 5
        """, request_id=request_id, project_id=project_id)
        return self.cursor.fetchone() is not None

    def pm_project_window(self, project_id: str, employee_id: str) -> tuple[datetime, datetime] | None:
        self.cursor.execute(f"""
            SELECT p.착수일자, p.종료예정일자 FROM DBPROJECT_DEMO.프로젝트 p
            WHERE p.프로젝트번호 = :project_id AND {ACTIVE_PROJECT}
              AND EXISTS (
                SELECT 1 FROM DBPROJECT_DEMO.프로젝트투입 a
                JOIN DBPROJECT_DEMO.직무 j ON j.직무번호 = a.직무번호
                WHERE a.프로젝트번호 = p.프로젝트번호 AND a.직원번호 = :employee_id
                  AND j.직무명 = 'PM' AND a.투입시작일 <= SYSDATE
                  AND NVL(a.투입종료일, DATE '9999-12-31') >= SYSDATE
              )
        """, project_id=project_id, employee_id=employee_id)
        return self.cursor.fetchone()

    def duplicate_request(self, actor: Actor, data: CreateRequest) -> int | None:
        self.cursor.execute("""
            SELECT MIN(요청번호) FROM DBPROJECT_DEMO.투입요청
            WHERE 요청자직원번호 = :employee_id AND 프로젝트번호 = :project_id
              AND 직무번호 = :job_id AND 필요인원 = :requested_count AND 요청투입률 = :requested_rate
              AND 요청시작일 = :start_date AND 요청종료일 = :end_date
              AND (요청사유 = :reason OR (요청사유 IS NULL AND :reason IS NULL))
        """, employee_id=actor.employee_id, **data.model_dump())
        row = self.cursor.fetchone()
        return row[0] if row else None

    def create(self, actor: Actor, data: CreateRequest) -> int:
        self.cursor.execute("SELECT DBPROJECT_DEMO.DEMO_REQUEST_SEQ.NEXTVAL FROM DUAL")
        request_id = self.cursor.fetchone()[0]
        self.cursor.execute("""
            INSERT INTO DBPROJECT_DEMO.투입요청 (
                요청번호, 프로젝트번호, 요청자직원번호, 직무번호, 필요인원, 요청시작일,
                요청종료일, 요청투입률, 요청사유
            ) VALUES (
                :request_id, :project_id, :employee_id, :job_id, :requested_count, :start_date,
                :end_date, :requested_rate, :reason
            )
        """, request_id=request_id, employee_id=actor.employee_id, **data.model_dump())
        return request_id

    def approve(self, actor: Actor, request_id: int, data: Approval) -> None:
        self.cursor.callproc(
            "DBPROJECT_DEMO.DBP_BR.APPROVE_REQUEST",
            [actor.employee_id, request_id, data.approved_count, data.approved_rate],
        )

    def requirements(self, request_id: int):
        self.cursor.execute("""
            SELECT t.기술번호, r.필수여부, r.최소기술등급
            FROM DBPROJECT_DEMO.투입요청 q
            JOIN DBPROJECT_DEMO.프로젝트요구기술 r ON r.프로젝트번호 = q.프로젝트번호
            JOIN DBPROJECT_DEMO.기술 t ON t.기술번호 = r.기술번호
            WHERE q.요청번호 = :request_id
        """, request_id=request_id)
        return self.cursor.fetchall()

    def developers(self, employee_id: str | None):
        self.cursor.execute("""
            SELECT d.직원번호, e.직원명, d.기술등급, t.기술번호, t.기술명, s.숙련도, s.경험개월수
            FROM DBPROJECT_DEMO.개발자 d
            JOIN DBPROJECT_DEMO.직원 e ON e.직원번호 = d.직원번호
            LEFT JOIN DBPROJECT_DEMO.보유기술 s ON s.직원번호 = d.직원번호
            LEFT JOIN DBPROJECT_DEMO.기술 t ON t.기술번호 = s.기술번호
            WHERE e.재직상태 = '재직' AND (:employee_id IS NULL OR d.직원번호 = :employee_id)
        """, employee_id=employee_id)
        return self.cursor.fetchall()

    def skilled_developer_count(self) -> int:
        self.cursor.execute("""
            SELECT COUNT(*)
            FROM DBPROJECT_DEMO.개발자 d
            JOIN DBPROJECT_DEMO.직원 e ON e.직원번호 = d.직원번호
            WHERE e.재직상태 = '재직'
              AND EXISTS (SELECT 1 FROM DBPROJECT_DEMO.보유기술 s WHERE s.직원번호 = d.직원번호)
        """)
        return self.cursor.fetchone()[0]

    def workloads(self, start: datetime, end: datetime, employee_id: str | None):
        self.cursor.execute("""
            SELECT a.직원번호, a.투입시작일, a.투입종료일, a.투입률
            FROM DBPROJECT_DEMO.프로젝트투입 a
            JOIN DBPROJECT_DEMO.개발자 d ON d.직원번호 = a.직원번호
            WHERE a.투입시작일 <= :period_end
              AND NVL(a.투입종료일, DATE '9999-12-31') >= :period_start
              AND (:employee_id IS NULL OR a.직원번호 = :employee_id)
        """, period_start=start, period_end=end, employee_id=employee_id)
        return self.cursor.fetchall()

    def assign(self, request: RequestDetail, data: AssignmentInput) -> None:
        self.cursor.execute("""
            INSERT INTO DBPROJECT_DEMO.프로젝트투입 (
                투입번호, 프로젝트번호, 직원번호, 직무번호, 투입시작일, 투입종료일, 투입률, 요청번호
            ) VALUES (
                DBPROJECT_DEMO.DEMO_ASSIGNMENT_SEQ.NEXTVAL, :project_id, :employee_id,
                :job_id, :start_date, :end_date, :rate, :request_id
            )
        """, project_id=request.project_id, job_id=request.job_id, rate=request.approved_rate,
             request_id=request.request_id, **data.model_dump())
